"""验证大库脚本的试验投影和当前评分入口等价，无需 PostgreSQL 或几何网格。"""

from pathlib import Path
from unittest import TestCase

from scripts.benchmark_large_library import _fixture, _project_work, _rank


class LargeLibraryBenchmarkTests(TestCase):
    """用小批合成特征覆盖裁剪依赖。真实规模计时由压测入口独立运行。"""

    def test_projection_preserves_transfer_and_gate_inputs(self):
        """开启 D3 转 D7 时保留孔证据，并保留 D5 门禁的几何输入。"""
        work = _fixture(12, optional_only=True, directory=Path("."))
        work["rule"]["both_missing"] = "D3_TO_D7"
        projected = _project_work(work)
        feature = projected["query_payload"]
        self.assertNotIn("d1_basic", feature)
        self.assertIn("d7_holes", feature)
        self.assertEqual(feature["d6_obb"], work["query_payload"]["d6_obb"])
        self.assertEqual(feature["d4_surface"], {"total_area_mm2": 30000.0})
        self.assertEqual(feature["topology"], {"is_open_shell": False})
        self.assertEqual(feature["cache_refs"], {
            "glb_coord_matrix": work["query_payload"]["cache_refs"]["glb_coord_matrix"],
        })
        ranking, _ = _rank(work)
        self.assertEqual(_rank(projected)[0], ranking)
        self.assertEqual(ranking["results"][0]["breakdown"]["D3"]["status"], "BOTH_MISSING_TRANSFERRED_TO_D7")

    def test_projection_preserves_missing_features_and_truncation(self):
        """混合有效、缺失和跨版本特征时，保留输出顺序与 K 截断诊断。"""
        work = _fixture(12, optional_only=False, directory=Path("."))
        work["candidates"][0]["feature_payload"] = None
        work["candidates"][1]["feature_payload"]["feature_version"] = "0.9.0"
        work["budget"] = 1
        ranking, _ = _rank(work)
        self.assertEqual(_rank(_project_work(work))[0], ranking)
        self.assertEqual(ranking["termination"], "truncated_by_k")
        self.assertIsNotNone(ranking["max_untested_upper"])
        self.assertEqual([row["model_id"] for row in ranking["needs_review"]][:2], [1, 2])
