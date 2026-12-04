"""用 NumPy、OCCT 和 libigl 验证几何门禁，测试内构造夹具并清理临时产物。"""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from app.compare.rule import AlignmentLimits
from app.compare.worker import _load_mesh
from app.geometry_engine import alignment_d5
from app.geometry_engine.alignment_d5 import align_surfaces, prepare_surface
from app.geometry_engine.mesh_artifacts import CAD_TO_SCENE, write_surface_samples
from app.geometry_engine.step_input import ParseLimits
from app.geometry_engine.worker_runner import OcctPool

_DEMO = Path(__file__).resolve().parents[3] / "Demo/samples/rehearsal"
_CHIRAL_VERTICES = np.array([[0., 0., 0.], [70., 0., 0.], [8., 38., 0.], [5., 9., 20.]])
_CHIRAL_FACES = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]])


def _surface(path, vertices, faces, *, invariants=None):
    center = vertices[:4].mean(axis=0)
    _, axes = np.linalg.eigh(np.cov((vertices[:4] - center).T))
    if np.linalg.det(axes) < 0:
        axes[:, -1] *= -1
    payload = dict(invariants or {})
    payload["d6_obb"] = dict(payload.get("d6_obb", {}), centroid_mm=center, principal_axes=axes)
    payload["cache_refs"] = {"glb_coord_matrix": CAD_TO_SCENE}
    write_surface_samples(path, vertices, faces)
    return prepare_surface(_load_mesh(path, with_samples=True), payload)


def _invariant_payload(volume=8866.67, area=3500.0, dims=(70., 38., 20.), *, open_shell=False):
    return {
        "d2_volume": {"volume_available": True, "volume_mm3": volume},
        "d4_surface": {"total_area_mm2": area},
        "d6_obb": {"dims_sorted_mm": list(dims)},
        "topology": {"is_open_shell": open_shell},
    }


class AlignmentTests(unittest.TestCase):
    """用实际距离树验证可发布姿态和两类安全分流。"""

    def test_batches_only_active_starts_and_splits_full_surface(self):
        """验证早停初值退出、双向拟合各一次查询及全量距离按原采样次序回填。"""
        with TemporaryDirectory() as temp:
            surface = _surface(Path(temp) / "batch.npz", _CHIRAL_VERTICES, _CHIRAL_FACES)
            poses = np.repeat(np.eye(4)[None], 2, axis=0)
            poses[1, 0, 3] = 2
            original_closest = type(surface).closest
            query_sizes = []

            def closest(instance, points):
                query_sizes.append(len(points))
                return original_closest(instance, points)

            def update(moved, fixed, normals):
                self.assertEqual(moved.shape[1:], (576, 3))
                self.assertEqual(moved.shape, fixed.shape)
                self.assertEqual(moved.shape, normals.shape)
                delta = np.repeat(np.eye(4)[None], len(moved), axis=0)
                delta[:, 0, 3] = 1 if len(moved) == 2 else 2
                motion = [0, 1] if len(moved) == 2 else [0]
                return delta, np.array(motion)

            trim_pairs = alignment_d5._trim_pairs

            def stable_trim(pairs, check):
                rows, _ = trim_pairs(pairs, check)
                return rows, np.zeros_like(check)

            with patch.object(type(surface), "closest", closest):
                with (patch.object(alignment_d5, "_rigid_updates", side_effect=update),
                      patch.object(alignment_d5, "_trim_pairs", side_effect=stable_trim)):
                    refined = alignment_d5._refine(surface, surface, poses)
                np.testing.assert_array_equal(refined[:, 0, 3], [1, 5])
                self.assertEqual(query_sizes, [640, 640, 320, 320])

                query_sizes.clear()
                alignment_d5._fit_rms(surface, surface, refined)
                self.assertEqual(query_sizes, [640, 640])

                query_sizes.clear()
                points = alignment_d5._apply(surface.points, refined)
                actual = alignment_d5._squared_distances(surface, points)
                self.assertEqual(sum(query_sizes), points.shape[0] * points.shape[1])
                self.assertGreater(len(query_sizes), 1)
                self.assertLess(max(query_sizes), 10_000)
                expected = np.stack([original_closest(surface, part)[0] for part in points])
                np.testing.assert_array_equal(actual, expected)

    def test_boundary_tie_replays_from_original_pose(self):
        """命中三角形边界后，初值从原始姿态走兼容求解，已分叉姿态不带入重算。"""
        with TemporaryDirectory() as temp:
            surface = _surface(Path(temp) / "edge.npz", _CHIRAL_VERTICES, _CHIRAL_FACES)
            triangle = surface.mesh.vertices[surface.mesh.faces[0]]
            points = np.array([[triangle.mean(axis=0), triangle[:2].mean(axis=0)]])
            boundary = alignment_d5._near_mesh_boundary(surface, points, np.zeros((1, 2), dtype=int),
                                                        np.array([True]))
            np.testing.assert_array_equal(boundary, [[False, True]])

            initial = np.eye(4)[None]
            trim_pairs = alignment_d5._trim_pairs
            detections = iter((False, True, False))

            def trim(pairs, check):
                rows, _ = trim_pairs(pairs, check)
                return rows, np.array([next(detections)])

            first = np.eye(4)[None]
            first[0, 0, 3] = 1
            compatible = np.eye(4)
            compatible[0, 3] = 3
            with (patch.object(alignment_d5, "_trim_pairs", side_effect=trim),
                  patch.object(alignment_d5, "_rigid_updates", return_value=(first, np.ones(1))) as batch,
                  patch.object(alignment_d5, "_compatibility_update", return_value=(compatible, 0.)) as legacy):
                refined = alignment_d5._refine(surface, surface, initial)
        self.assertEqual(batch.call_count, 1)
        self.assertEqual(legacy.call_count, 1)
        np.testing.assert_array_equal(refined[0], compatible)

    def test_batch_rigid_update_falls_back_only_for_rank_deficiency(self):
        """混合雅可比执行一次批量 SVD，退化初值单独求解点到点变换。"""
        rng = np.random.default_rng(6)
        moved = rng.standard_normal((2, 576, 3))
        shift = np.array([0.01, -0.02, 0.03])
        fixed = moved + shift
        normals = rng.standard_normal(moved.shape)
        normals[1] = [0, 0, 1]
        with patch.object(np.linalg, "svd", wraps=np.linalg.svd) as svd:
            delta, _ = alignment_d5._rigid_updates(moved, fixed, normals)
        self.assertEqual([call.args[0].shape for call in svd.call_args_list], [(2, 576, 6), (3, 3)])
        self.assertEqual(svd.call_args_list[0].kwargs, {"full_matrices": False})
        expected = np.repeat(np.eye(4)[None], 2, axis=0)
        expected[:, :3, 3] = shift
        np.testing.assert_allclose(delta, expected, rtol=0, atol=1e-12)

    def test_pose_distance_keeps_precision_near_zero_and_pi(self):
        """批量旋转与姿态角在零角、预筛阈值及接近 180 度时保持双精度。"""
        angles = np.array([0., 1e-12, np.deg2rad(0.05), np.pi - 1e-12])
        rotvec = np.zeros((len(angles), 3))
        rotvec[:, 2] = angles
        poses = np.repeat(np.eye(4)[None], len(angles), axis=0)
        poses[:, :3, :3] = alignment_d5._rodrigues(rotvec)
        np.testing.assert_allclose(poses[:, 1, 0], np.sin(angles), rtol=0, atol=1e-15)
        np.testing.assert_allclose(poses[:, 0, 0], np.cos(angles), rtol=0, atol=1e-15)
        for expected, pose in zip(angles, poses):
            with self.subTest(angle=expected):
                angle, shift = alignment_d5._pose_distance(pose, np.eye(4), np.zeros(3))
                np.testing.assert_allclose(np.deg2rad(angle), expected, rtol=0, atol=1e-15)
                self.assertEqual(shift, 0.)

    def test_mirror_and_split_surface(self):
        """同一曲面的拆分网格仍贴合，镜像只能形成诊断，不能发布姿态。"""
        vertices, faces = _CHIRAL_VERTICES, _CHIRAL_FACES
        a, b, c = faces[0]
        subdivided = np.vstack((vertices, vertices[[a, b, c]].mean(axis=0)))
        split_faces = np.vstack((faces[1:], [[a, b, 4], [b, c, 4], [c, a, 4]]))
        with TemporaryDirectory() as temp:
            root = Path(temp)
            base = _surface(root / "base.npz", vertices, faces)
            split = _surface(root / "split.npz", subdivided, split_faces)
            mirror = _surface(root / "mirror.npz", vertices * [-1, 1, 1], faces[:, [0, 2, 1]])
            same = align_surfaces(base, split, AlignmentLimits())
            self.assertFalse(same["needs_review"])
            self.assertLess(same["overall"]["candidate_to_query"]["rms_mm"], 1e-5)
            reflected = align_surfaces(base, mirror, AlignmentLimits())
            self.assertEqual(reflected["review_reason"], "HANDEDNESS_MISMATCH")
            self.assertLess(reflected["mirror_diagnostic"]["candidate_to_query"]["rms_mm"], 1e-5)
            self.assertIsNone(reflected["mirror_skip_reason"])
            self.assertIsNone(reflected["transform_mm"])
            self.assertIsNone(reflected["scene_matrix"])

    def test_open_shell_mirror_still_diagnoses_handedness(self):
        """开壳标志优先于其他不变量，即使旧载荷带有体积也保留真实镜像诊断。"""
        vertices, faces = _CHIRAL_VERTICES, _CHIRAL_FACES
        a, b, c = faces[0]
        # 裁去一小块三角面形成开口，保留其余镜像曲面供真实 AABB 配准。
        clipped = np.vstack((vertices, 0.99 * vertices[a] + 0.01 * vertices[[b, c]]))
        open_faces = np.vstack((faces[1:], [[4, b, c], [4, c, 5]]))
        with TemporaryDirectory() as temp:
            root = Path(temp)
            query = _surface(root / "query.npz", vertices, faces, invariants=_invariant_payload())
            mirror = _surface(root / "open_mirror.npz", clipped * [-1, 1, 1], open_faces[:, [0, 2, 1]],
                              invariants=_invariant_payload(volume=4000.0, open_shell=True))
            result = align_surfaces(query, mirror, AlignmentLimits())
        self.assertIsNone(mirror.rigid_invariants)
        self.assertEqual(result["review_reason"], "HANDEDNESS_MISMATCH")
        self.assertIsNotNone(result["mirror_diagnostic"])
        self.assertIsNone(result["mirror_skip_reason"])
        self.assertIsNone(result["scene_matrix"])

    def test_closed_invariant_mismatch_skips_mirror_with_obb_protection(self):
        """闭合异形件跳过镜像 ICP；相邻 OBB 边接近时仅凭体积和面积判定。"""
        vertices, faces = _CHIRAL_VERTICES, _CHIRAL_FACES
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with self.subTest(case="闭合异形件"):
                query = _surface(root / "query.npz", vertices, faces, invariants=_invariant_payload())
                different = _surface(root / "scaled.npz", vertices * 1.5, faces,
                                     invariants=_invariant_payload(29925., 7875., (105., 57., 30.)))
                with patch.object(alignment_d5, "_trials", wraps=alignment_d5._trials) as trials:
                    result = align_surfaces(query, different, AlignmentLimits())
                self.assertEqual([call.kwargs["reflect"] for call in trials.call_args_list], [False])
                self.assertTrue(result["needs_review"])
                self.assertEqual(result["accepted_poses"], 0)
                self.assertEqual(result["review_reason"], "ALIGNMENT_FAILED")
                self.assertEqual(result["mirror_skip_reason"], "INVARIANT_MISMATCH")
                self.assertIsNone(result["mirror_diagnostic"])
                self.assertIsNone(result["scene_matrix"])
            with self.subTest(case="简并 OBB 误差"):
                # 保持面积与体积一致，只让查询件的长边与中边接近，验证任一方触发保护。
                query = _surface(root / "near_square.npz", vertices, faces,
                                 invariants=_invariant_payload(dims=(70., 68., 20.)))
                mirror = _surface(root / "near_square_mirror.npz", vertices * [-1, 1, 1], faces[:, [0, 2, 1]],
                                  invariants=_invariant_payload(dims=(95., 71., 20.)))
                result = align_surfaces(query, mirror, AlignmentLimits())
                self.assertEqual(result["review_reason"], "HANDEDNESS_MISMATCH")
                self.assertIsNotNone(result["mirror_diagnostic"])
                self.assertIsNone(result["mirror_skip_reason"])

    def test_missing_rigid_invariant_preserves_mirror_diagnosis(self):
        """缺少任一新字段时保持正常配准和镜像诊断。"""
        vertices, faces = _CHIRAL_VERTICES, _CHIRAL_FACES
        incomplete = _invariant_payload(volume=4000.0)
        del incomplete["d6_obb"]["dims_sorted_mm"]
        with TemporaryDirectory() as temp:
            root = Path(temp)
            query = _surface(root / "query.npz", vertices, faces, invariants=_invariant_payload())
            mirror = _surface(root / "legacy_mirror.npz", vertices * [-1, 1, 1], faces[:, [0, 2, 1]],
                              invariants=incomplete)
            result = align_surfaces(query, mirror, AlignmentLimits())
        self.assertIsNone(mirror.rigid_invariants)
        self.assertEqual(result["review_reason"], "HANDEDNESS_MISMATCH")
        self.assertIsNotNone(result["mirror_diagnostic"])
        self.assertIsNone(result["mirror_skip_reason"])

    def test_demo_symmetry_withholds_overlay(self):
        """已知中心对称件有多个可拟合的右手姿态，禁止双色叠加。"""
        with TemporaryDirectory() as temp, OcctPool(ParseLimits(), workers=1) as pool:
            root = Path(temp)
            surfaces = []
            for i, source in enumerate(("queries/SHOW-SYMMETRIC.step", "history/SHOW-S01.step")):
                mesh = root / f"{i}.npz"
                payload = pool.extract_features(_DEMO / source, feature_version="1.0.0", mesh_target=mesh)
                surfaces.append(prepare_surface(_load_mesh(mesh, with_samples=True), payload))
        result = align_surfaces(*surfaces, AlignmentLimits())
        self.assertEqual(result["review_reason"], "SYMMETRY_AMBIGUITY")
        self.assertGreaterEqual(result["accepted_poses"], 2)
        self.assertIsNone(result["scene_matrix"])

    def test_degenerate_c2_flange_withholds_overlay(self):
        """体积惯性矩简并的方形法兰旋转后仍有多个合格姿态，必须禁止叠加。"""
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from OCP.BRepGProp import BRepGProp
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
        from OCP.GProp import GProp_GProps
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
        from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf

        shape = BRepPrimAPI_MakeBox(gp_Pnt(-60, -60, 0), 120, 120, 10).Shape()
        normal = gp_Dir(0, 0, 1)
        # 同深盲孔成对分布，半径×偏心距均为 120，抵消两平面主矩之差。
        # 两对孔径不同破坏 90° 旋转对称，单面盲孔破坏翻面对称。
        for x, y, radius in ((30, 0, 4), (-30, 0, 4), (0, 40, 3), (0, -40, 3)):
            hole = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, 3), normal), radius, 8).Shape()
            shape = BRepAlgoAPI_Cut(shape, hole).Shape()

        mass = GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, mass)
        inertia = mass.MatrixOfInertia()
        reference = inertia.Value(1, 1)
        np.testing.assert_allclose(inertia.Value(2, 2), reference, rtol=1e-12, atol=0)
        self.assertLess(abs(inertia.Value(1, 2)), reference * 1e-12)
        self.assertGreater(inertia.Value(3, 3), reference * 1.5)

        rotation = gp_Trsf()
        rotation.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), normal), np.deg2rad(30))
        rotated = BRepBuilderAPI_Transform(shape, rotation, True).Shape()
        with TemporaryDirectory() as temp, OcctPool(ParseLimits(), workers=1) as pool:
            surfaces = []
            for name, part in (("query", shape), ("rotated", rotated)):
                source = Path(temp) / f"{name}.step"
                mesh = source.with_suffix(".npz")
                writer = STEPControl_Writer()
                self.assertEqual(writer.Transfer(part, STEPControl_AsIs), IFSelect_RetDone)
                self.assertEqual(writer.Write(str(source)), IFSelect_RetDone)
                payload = pool.extract_features(source, feature_version="1.0.0", mesh_target=mesh)
                surfaces.append(prepare_surface(_load_mesh(mesh, with_samples=True), payload))

        result = align_surfaces(*surfaces, AlignmentLimits())
        self.assertTrue(result["needs_review"])
        self.assertEqual(result["review_reason"], "SYMMETRY_AMBIGUITY")
        self.assertGreaterEqual(result["accepted_poses"], 2)
        self.assertTrue(any(abs(pose["angle_deg"] - 180) < 1 for pose in result["disagreements"]))
        self.assertIsNone(result["transform_mm"])
        self.assertIsNone(result["scene_matrix"])
