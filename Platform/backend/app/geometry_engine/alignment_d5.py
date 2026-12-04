"""在任务级子进程执行 D5 刚体精排。依赖 NumPy、libigl 和兼容求解所需的 SciPy。"""

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import permutations, product
from math import isfinite
from numbers import Real
from typing import TYPE_CHECKING

import igl
import numpy as np
from scipy.spatial.transform import Rotation

from app.compare.rule import AlignmentLimits

if TYPE_CHECKING:
    from app.compare.worker import Mesh

_FIT_POINTS = 320
_ICP_ITERATIONS = 14
_TRIM_FRACTION = 0.90
_STOP_MM = 0.0001
_CLOSEST_BATCH_POINTS = 9_999
_SVD_RCOND = 1e-8
_BARYCENTRIC_EDGE_TOL = 1e-9
_TRIM_TIE_TOL = 1e-10
_REFLECTION = np.diag([-1., 1., 1.])
_INVARIANT_RELATIVE_TOL = 0.20
_NEAR_EQUAL_OBB_TOL = 0.20


@dataclass(frozen=True)
class _Surface:
    """持有候选或查询的毫米网格、AABB、法向和特征。只在对比子进程中构造。"""

    mesh: "Mesh"
    tree: igl.AABB
    normals: np.ndarray
    edge_gradients: np.ndarray
    points: np.ndarray
    fit_points: np.ndarray
    axes: np.ndarray
    center: np.ndarray
    scene: np.ndarray
    rigid_invariants: tuple[float, float, tuple[float, ...]] | None = None

    def closest(self, points: np.ndarray):
        """对 points 批量查询曲面最近点、平方距离和面索引；libigl 计算异常向上传播。"""
        return self.tree.squared_distance(self.mesh.vertices, self.mesh.faces, points)


@dataclass(frozen=True)
class _Trial:
    """保存一个候选刚体姿态及双向距离统计，供拟合与安全判定共用。"""

    pose: np.ndarray
    overall: tuple[dict, dict]

    @property
    def key(self) -> tuple[float, ...]:
        """无参数，返回双向 RMS、P95、最大值的各自较大值，用于稳定排序。"""
        return tuple(max(item[name] for item in self.overall) for name in ("rms_mm", "p95_mm", "max_mm"))


def prepare_surface(mesh: "Mesh", payload: dict) -> _Surface:
    """用 mesh 和同版本 payload 初始化曲面与 AABB，返回任务内曲面。

    退化网格、缺采样、无效主轴或场景矩阵时抛 ValueError。
    缺少镜像筛选所用的不变量时，仍可配准并沿用镜像诊断。
    """
    points = mesh.sample_points
    if points is None or len(points) < 6500:
        raise ValueError("缺少必需的表面采样")
    triangles = mesh.vertices[mesh.faces]
    sides = triangles[:, 1:] - triangles[:, :1]
    normal = np.cross(sides[:, 0], sides[:, 1])
    areas = np.linalg.norm(normal, axis=1)
    if not np.isfinite(areas).all() or (areas <= 1e-12).any():
        raise ValueError("网格包含退化面")
    obb = payload.get("d6_obb") or {}
    center = np.asarray(obb.get("centroid_mm"), dtype=float)
    axes = np.asarray(obb.get("principal_axes"), dtype=float)
    scene = np.asarray((payload.get("cache_refs") or {}).get("glb_coord_matrix"), dtype=float)
    if (center.shape != (3,) or not np.isfinite(center).all() or not _orthogonal(axes)
            or scene.shape != (4, 4) or not np.isfinite(scene).all()
            or not np.array_equal(scene[3], (0, 0, 0, 1))):
        raise ValueError("主轴或场景变换无效")
    # glTF 坐标换算必须是同一量纲的正行列式相似变换，防止叠加引入镜像或剪切。
    scale = np.linalg.norm(scene[:3, 0])
    if not scale or not _orthogonal(scene[:3, :3] / scale):
        raise ValueError("场景旋转或尺度无效")
    tree = igl.AABB()
    tree.init(mesh.vertices, mesh.faces)
    normals = normal / areas[:, None]
    # 用最近点的重心坐标识别落在三角形边或顶点上的潜在法向并列。
    edge_gradients = np.stack((np.cross(sides[:, 1], normals), np.cross(normals, sides[:, 0])), axis=1)
    edge_gradients /= areas[:, None, None]
    return _Surface(
        mesh, tree, normals, edge_gradients, points, points[:_FIT_POINTS], axes, center, scene,
        rigid_invariants=_read_rigid_invariants(payload, obb),
    )


# ---- 镜像诊断的不变量筛选 ----

def _read_rigid_invariants(payload, obb):
    volume, area, topology = (payload.get(key) for key in ("d2_volume", "d4_surface", "topology"))
    if not all(isinstance(section, Mapping) for section in (volume, area, topology)):
        return None
    if volume.get("volume_available") is not True or topology.get("is_open_shell") is not False:
        return None
    dims = obb.get("dims_sorted_mm")
    if not isinstance(dims, (tuple, list)) or len(dims) != 3:
        return None
    raw = (volume.get("volume_mm3"), area.get("total_area_mm2"), *dims)
    if any(isinstance(value, bool) or not isinstance(value, Real) for value in raw):
        return None
    try:
        volume_mm3, area_mm2, *lengths_mm = map(float, raw)
    except (OverflowError, ValueError):
        return None
    if (not all(isfinite(value) and value > 0 for value in (volume_mm3, area_mm2, *lengths_mm))
            or not lengths_mm[0] >= lengths_mm[1] >= lengths_mm[2]):
        return None
    return volume_mm3, area_mm2, tuple(lengths_mm)


def _relative_gap(left, right):
    scale = max(left, right)
    return abs(left / scale - right / scale)


def _invariants_mismatch(query, candidate):
    if query.rigid_invariants is None or candidate.rigid_invariants is None:
        return False
    query_volume, query_area, query_dims = query.rigid_invariants
    candidate_volume, candidate_area, candidate_dims = candidate.rigid_invariants
    if (_relative_gap(query_volume, candidate_volume) > _INVARIANT_RELATIVE_TOL
            or _relative_gap(query_area, candidate_area) > _INVARIANT_RELATIVE_TOL):
        return True
    # 相邻边接近时，简并惯性主轴可能在其平面内旋转，OBB 差异不足以否决镜像诊断。
    if any(_relative_gap(left, right) <= _NEAR_EQUAL_OBB_TOL
           for dims in (query_dims, candidate_dims) for left, right in zip(dims, dims[1:])):
        return False
    return any(_relative_gap(left, right) > _INVARIANT_RELATIVE_TOL
               for left, right in zip(query_dims, candidate_dims))


def align_surfaces(query: _Surface, candidate: _Surface, limits: AlignmentLimits) -> dict:
    """精排 query 与 candidate，返回双向距离、诊断、门禁和可发布的候选至查询变换。

    镜像因不变量不符而跳过时，内存结果含 mirror_skip_reason；其他结果该字段为 None。
    两个曲面须由任务进程准备。数值异常向上传播，由任务进程将候选分流为待复核。
    """
    trials = _trials(query, candidate, limits, reflect=False)
    unique = []
    for trial in trials:
        if not any(
            angle <= limits.dedup_angle_deg and shift <= limits.dedup_center_mm
            for angle, shift in (_pose_distance(trial.pose, other.pose, candidate.center) for other in unique)
        ):
            unique.append(trial)
    accepted = [trial for trial in unique if _fits(trial, limits)]
    disagreements = []
    # 在同一候选的采样质心判位移，避免将远离模型的世界坐标原点当成姿态差。
    sample_center = candidate.points.mean(axis=0)
    for i, trial in enumerate(accepted):
        for j, other in enumerate(accepted[:i]):
            angle, shift = _pose_distance(trial.pose, other.pose, sample_center)
            if angle > limits.ambiguity_angle_deg or shift > limits.ambiguity_center_mm:
                disagreements.append({"poses": [j, i], "angle_deg": angle, "centroid_shift_mm": shift})

    best = accepted[0] if accepted else unique[0]
    reason = "SYMMETRY_AMBIGUITY" if disagreements else (None if accepted else "ALIGNMENT_FAILED")
    mirror_overall = None
    mirror_skip_reason = None
    if not disagreements and best.key[0] >= limits.mirror_margin_mm:
        # 只有已确定要待复核的候选允许跳过，合格右手姿态仍保留原镜像诊断分支。
        if not accepted and _invariants_mismatch(query, candidate):
            mirror_skip_reason = "INVARIANT_MISMATCH"
        else:
            # 左手系试探只产生诊断距离，不进入候选姿态集、D5 得分或叠加矩阵。
            mirror = _trials(query, candidate, limits, reflect=True)
            mirror_best = next((trial for trial in mirror if _fits(trial, limits)), None)
            if mirror_best is not None:
                mirror_overall = _directions(mirror_best)
                if (mirror_best.key[0] <= best.key[0] * limits.mirror_rms_ratio
                        and best.key[0] - mirror_best.key[0] >= limits.mirror_margin_mm
                        and mirror_best.key[1] <= best.key[1]):
                    reason = "HANDEDNESS_MISMATCH"

    result = {
        "starts": 24, "unique_poses": len(unique), "accepted_poses": len(accepted),
        "overall": _directions(best), "mirror_diagnostic": mirror_overall,
        "mirror_skip_reason": mirror_skip_reason,
        "disagreements": disagreements, "needs_review": reason is not None, "review_reason": reason,
        "transform_mm": None, "scene_matrix": None,
    }
    if reason is None:
        if not _orthogonal(best.pose[:3, :3]):
            raise ValueError("求得的姿态不满足右手系")
        result["transform_mm"] = best.pose.tolist()
        # 候选 GLB 先逆转到候选毫米，再刚体运动，最后映射到查询 GLB。
        result["scene_matrix"] = (query.scene @ best.pose @ np.linalg.inv(candidate.scene)).tolist()
    return result


def _orthogonal(rotation):
    return (rotation.shape == (3, 3) and np.isfinite(rotation).all()
            and np.linalg.det(rotation) > 0
            and np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-8, rtol=0))


def _apply(points, poses):
    return points @ poses[..., :3, :3].swapaxes(-1, -2) + poses[..., None, :3, 3]


def _inverse(points, poses):
    return (points - poses[..., None, :3, 3]) @ poses[..., :3, :3]


def _pose_distance(a, b, center):
    relative = a[:3, :3] @ b[:3, :3].T
    # 用反对称部分恢复正弦，避免仅依赖迹时在小角度下损失精度。
    skew = relative - relative.T
    sine = 0.5 * np.linalg.norm(skew[[2, 0, 1], [1, 2, 0]])
    cosine = 0.5 * (np.trace(relative) - 1)
    angle = np.arctan2(sine, cosine)
    shift = np.linalg.norm(_apply(center, a) - _apply(center, b))
    return float(np.degrees(angle)), float(shift)


def _seeds(query, candidate, reflect):
    source_axes = candidate.axes @ _REFLECTION if reflect else candidate.axes
    for order in permutations(range(3)):
        for sign in product((-1, 1), repeat=3):
            rotation = (query.axes[:, order] * sign) @ source_axes.T
            if (np.linalg.det(rotation) < 0) == reflect:
                pose = np.eye(4)
                pose[:3, :3] = rotation
                pose[:3, 3] = query.center - rotation @ candidate.center
                yield pose


def _near_mesh_boundary(surface, points, faces, check):
    boundary = np.zeros(faces.shape, dtype=bool)
    if not check.any():
        return boundary
    selected = faces[check]
    relative = points[check] - surface.mesh.vertices[surface.mesh.faces[selected, 0]]
    uv = np.einsum("npi,npti->npt", relative, surface.edge_gradients[selected])
    boundary[check] = ((uv <= _BARYCENTRIC_EDGE_TOL).any(axis=2)
                       | (uv.sum(axis=2) >= 1 - _BARYCENTRIC_EDGE_TOL))
    return boundary


def _pairs(query, candidate, poses, check):
    moved = _apply(candidate.fit_points, poses)
    inverse = _inverse(query.fit_points, poses)
    # 每个方向最多 24 × 320 点，展平查询后按原初值和采样点次序还原。
    forward, q_idx, fixed = query.closest(moved.reshape(-1, 3))
    backward, c_idx, nearest = candidate.closest(inverse.reshape(-1, 3))
    forward = forward.reshape(moved.shape[:2])
    backward = backward.reshape(inverse.shape[:2])
    q_idx, c_idx = q_idx.reshape(forward.shape), c_idx.reshape(backward.shape)
    fixed, nearest = fixed.reshape(moved.shape), nearest.reshape(inverse.shape)
    rotation_t = poses[:, :3, :3].swapaxes(-1, -2)
    return (
        (forward, moved, fixed, query.normals[q_idx], _near_mesh_boundary(query, fixed, q_idx, check)),
        (backward, _apply(nearest, poses), np.broadcast_to(query.fit_points, inverse.shape),
         candidate.normals[c_idx] @ rotation_t, _near_mesh_boundary(candidate, nearest, c_idx, check)),
    )


def _trim_pairs(pairs, check):
    rows = []
    unstable = np.zeros(len(check), dtype=bool)
    for squared, source, target, normal, boundary in pairs:
        count = max(1, int(squared.shape[1] * _TRIM_FRACTION))
        ordered = np.argpartition(squared, count - 1, axis=1)
        keep = ordered[:, :count]
        batch = np.arange(len(squared))[:, None]
        rows.append((source[batch, keep], target[batch, keep], normal[batch, keep]))
        if check.any():
            kept_boundary = boundary[batch, keep].any(axis=1)
            cutoff = squared[batch[:, 0], keep[:, -1]]
            excluded = squared[batch, ordered[:, count:]].min(axis=1)
            trim_tie = excluded - cutoff <= _TRIM_TIE_TOL * np.maximum(1., cutoff)
            unstable |= check & (kept_boundary | trim_tie)
    return tuple(np.concatenate(pair, axis=1) for pair in zip(*rows)), unstable


def _rodrigues(rotvec):
    angle = np.linalg.norm(rotvec, axis=1)
    # 将 Rodrigues 公式按半角展开。零角附近用级数保持 sin(θ/2) / θ 的连续性。
    scale = np.divide(np.sin(angle / 2), angle,
                      out=0.5 - angle**2 / 48 + angle**4 / 3840, where=angle > 1e-3)
    x, y, z = (rotvec * scale[:, None]).T
    w = np.cos(angle / 2)
    xx, yy, zz, ww = x * x, y * y, z * z, w * w
    return np.stack((
        xx - yy - zz + ww, 2 * (x * y - z * w), 2 * (x * z + y * w),
        2 * (x * y + z * w), -xx + yy - zz + ww, 2 * (y * z - x * w),
        2 * (x * z - y * w), 2 * (y * z + x * w), -xx - yy + zz + ww,
    ), axis=1).reshape(-1, 3, 3)


def _point_update(relative, fixed, center):
    target_center = fixed.mean(axis=0)
    left, _, right_t = np.linalg.svd(relative.T @ (fixed - target_center))
    correction = np.diag([1, 1, np.sign(np.linalg.det(right_t.T @ left.T))])
    return right_t.T @ correction @ left.T, target_center - center


def _rigid_updates(moved, fixed, normals):
    center = moved.mean(axis=1)
    relative = moved - center[:, None, :]
    jacobian = np.concatenate((np.cross(relative, normals), normals), axis=2)
    residual = np.einsum("npi,npi->np", normals, fixed - moved)
    u, values, vh = np.linalg.svd(jacobian, full_matrices=False)
    full_rank = (values > _SVD_RCOND * values[:, :1]).all(axis=1)

    # 只对满秩问题除以奇异值，避免法方程放大条件数。
    projected = np.einsum("npi,np->ni", u[full_rank], residual[full_rank])
    steps = np.einsum("nji,nj->ni", vh[full_rank], projected / values[full_rank])
    rotation = np.empty((len(moved), 3, 3))
    shift = np.empty_like(center)
    rotation[full_rank] = _rodrigues(steps[:, :3])
    shift[full_rank] = steps[:, 3:]
    for index in np.flatnonzero(~full_rank):
        # 点到面退化时逐个回退点到点 SVD，纠正符号以维持刚体手性。
        rotation[index], shift[index] = _point_update(relative[index], fixed[index], center[index])

    delta = np.broadcast_to(np.eye(4), (len(moved), 4, 4)).copy()
    delta[:, :3, :3] = rotation
    delta[:, :3, 3] = center + shift - (rotation @ center[..., None])[..., 0]
    motion = relative @ rotation.swapaxes(-1, -2) - relative + shift[:, None, :]
    return delta, np.linalg.norm(motion, axis=2).max(axis=1)


def _compatibility_update(moved, fixed, normals):
    # 同一最近点的面法向或截尾次序可能因舍入改变，沿用旧求解及旋转的算术路径。
    center = moved.mean(axis=0)
    relative = moved - center
    jacobian = np.column_stack((np.cross(relative, normals), normals))
    residual = np.einsum("ij,ij->i", normals, fixed - moved)
    step, _, rank, _ = np.linalg.lstsq(jacobian, residual, rcond=_SVD_RCOND)
    if rank < 6:
        rotation, shift = _point_update(relative, fixed, center)
    else:
        rotation = Rotation.from_rotvec(step[:3]).as_matrix()
        shift = step[3:]
    delta = np.eye(4)
    delta[:3, :3] = rotation
    delta[:3, 3] = center + shift - rotation @ center
    motion = np.linalg.norm(relative @ rotation.T - relative + shift, axis=1).max()
    return delta, motion


def _refine(query, candidate, poses, *, compatibility=False):
    seeds = poses.copy()
    active = np.ones(len(poses), dtype=bool)
    legacy = np.full(len(poses), compatibility, dtype=bool)
    replay = np.zeros(len(poses), dtype=bool)
    for iteration in range(_ICP_ITERATIONS):
        indices = np.flatnonzero(active)
        current = poses[indices]
        check = ~legacy[indices]
        rows, unstable = _trim_pairs(_pairs(query, candidate, current, check), check)
        if iteration == 0:
            legacy[indices[unstable]] = True
        elif unstable.any():
            # 已有过批量更新的姿态可能带入舍入偏差，稍后从原初值重算。
            replay[indices[unstable]] = True
            active[indices[unstable]] = False
            indices, current = indices[~unstable], current[~unstable]
            rows = tuple(values[~unstable] for values in rows)
            if not len(indices):
                break

        scalar = legacy[indices]
        delta = np.empty((len(indices), 4, 4))
        motion = np.empty(len(indices))
        if (~scalar).any():
            delta[~scalar], motion[~scalar] = _rigid_updates(*(values[~scalar] for values in rows))
        for index in np.flatnonzero(scalar):
            delta[index], motion[index] = _compatibility_update(*(values[index] for values in rows))

        # 先写回收敛当轮的更新，再移出掩码，保持初值位置和早停口径。
        poses[indices] = delta @ current
        active[indices] = ~(motion < _STOP_MM)
        if not active.any():
            break
    if replay.any():
        poses[replay] = _refine(query, candidate, seeds[replay], compatibility=True)
    return poses


def _summary(squared):
    if not np.isfinite(squared).all():
        raise ValueError("表面距离计算超出数值范围")
    distances = np.sqrt(np.maximum(squared, 0.))
    return {"count": len(distances), "rms_mm": float(np.sqrt(np.mean(np.maximum(squared, 0.)))),
            "p95_mm": float(np.quantile(distances, 0.95)), "max_mm": float(distances.max())}


def _squared_distances(surface, points):
    flat = points.reshape(-1, 3)
    if len(flat) <= _CLOSEST_BATCH_POINTS:
        return surface.closest(flat)[0].reshape(points.shape[:2])
    # 全采样按点数拆块，保持原顺序，避免触发 libigl 的隐式多线程。
    blocks = [surface.closest(flat[start:start + _CLOSEST_BATCH_POINTS])[0]
              for start in range(0, len(flat), _CLOSEST_BATCH_POINTS)]
    return np.concatenate(blocks).reshape(points.shape[:2])


def _fit_rms(query, candidate, poses):
    """批量计算各初值在拟合采样上的双向 RMS 最大值，供全表面精算预筛。"""
    forward = _squared_distances(query, _apply(candidate.fit_points, poses))
    backward = _squared_distances(candidate, _inverse(query.fit_points, poses))
    return np.maximum(np.sqrt(np.maximum(forward, 0.).mean(axis=1)),
                      np.sqrt(np.maximum(backward, 0.).mean(axis=1)))


def _trials(query, candidate, limits: AlignmentLimits, *, reflect):
    # 24 个初值仍完整执行刚体 ICP，但先以远紧于去重阈值的容差合并重复收敛解，
    # 再仅对可能通过门禁的候选（右手系至少保留最优 1 个）做全表面采样双向精算，
    # 避免大量错位/重复初值拖垮大库精排耗时并触发任务超时。
    poses = _refine(query, candidate, np.stack(list(_seeds(query, candidate, reflect))))
    refined = sorted(zip(_fit_rms(query, candidate, poses), poses), key=lambda item: item[0])

    pre_angle = min(limits.dedup_angle_deg * 0.25, 0.05)
    pre_center = min(limits.dedup_center_mm * 0.25, 0.02)
    screen_limit = limits.fit_rms_mm * 2.5
    distinct = []
    for fit_rms, pose in refined:
        if any(
            angle <= pre_angle and shift <= pre_center
            for angle, shift in (_pose_distance(pose, other_pose, candidate.center) for _, other_pose in distinct)
        ):
            continue
        distinct.append((fit_rms, pose))

    # 右手系至少评估第 1 个最优姿态以输出完整诊断；左手系镜像仅需评估有望达标的姿态。
    selected = [pose for index, (fit_rms, pose) in enumerate(distinct)
                if not (fit_rms > screen_limit and (reflect or index > 0))]
    if not selected:
        return []
    poses = np.stack(selected)
    forward = _squared_distances(query, _apply(candidate.points, poses))
    backward = _squared_distances(candidate, _inverse(query.points, poses))
    trials = [_Trial(pose, (_summary(fwd), _summary(bwd))) for pose, fwd, bwd in zip(poses, forward, backward)]
    return sorted(trials, key=lambda trial: trial.key)


def _fits(trial, limits):
    rms, p95, _ = trial.key
    return rms <= limits.fit_rms_mm and p95 <= limits.fit_p95_mm


def _directions(trial):
    return dict(zip(("candidate_to_query", "query_to_candidate"), trial.overall))
