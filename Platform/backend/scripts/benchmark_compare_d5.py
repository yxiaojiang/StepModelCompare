"""读取 PostgreSQL 与网格，借用生产算法建立 D5 基线，计算暂存随任务清理，报告写入文件或标准输出。"""

import argparse
from collections.abc import Mapping
from hashlib import file_digest, sha256
import json
from math import isfinite
import os
from pathlib import Path
from statistics import median
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic, perf_counter
from unittest.mock import patch


_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_BACKEND))
_DEFAULT_VAULT = _BACKEND.parents[1] / "Deploy" / "vault"
_INVARIANT_TOL = 0.20
_MATRIX_TOL = 1e-9
_REPORT_SCHEMA_VERSION = 1
_SNAPSHOT_FIELDS = (
    "needs_review", "review_reason", "unique_poses", "accepted_poses", "disagreement_count",
    "overall", "transform_mm", "scene_matrix",
)


def _digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _snapshot_inputs(settings, vault, enterprise_id, selected):
    from sqlalchemy import select

    from app.db.model_features import load_ready_features, vault_path
    from app.db.models import Model
    from app.db.session import build_engine
    from app.repository.rules import active_rule_snapshot

    engine = build_engine(settings)
    try:
        if engine.dialect.name != "postgresql":
            raise ValueError("基准要求 PostgreSQL 中已入库的生产特征")
        with engine.connect() as connection:
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = active_rule_snapshot(connection, enterprise_id)
            query = select(Model.id).where(Model.enterprise_id == enterprise_id, Model.status == "APPROVED")
            if selected:
                query = query.where(Model.id.in_(selected))
            ids = connection.execute(query.order_by(Model.id)).scalars().all()
            if selected and set(selected) != set(ids):
                raise ValueError("指定模型 ID 必须全部属于该企业且已入库")
            if not ids:
                raise ValueError("指定企业没有符合条件的已入库模型")
            rows = [
                row for start in range(0, len(ids), 512)
                for row in load_ready_features(connection, ids[start:start + 512], snapshot["feature_version"])
            ]
    finally:
        engine.dispose()

    missing = sorted(set(ids) - {row.model_id for row in rows})
    if missing:
        raise ValueError(f"以下模型缺少当前版本的就绪特征：{missing}")
    candidates = []
    for row in rows:
        try:
            mesh = vault_path(vault, row.sample_points_path)
            if mesh.suffix.lower() != ".npz" or not mesh.is_file():
                raise ValueError("网格缺失")
        except (OSError, ValueError):
            raise ValueError(f"模型 {row.model_id} 缺少可读取的库内 NPZ") from None
        candidates.append({"model_id": row.model_id, "mesh_path": str(mesh), "feature_payload": row.feature_payload})
    return snapshot, candidates


def _invariants(payload):
    volume, area, obb, topology = (payload.get(field) for field in ("d2_volume", "d4_surface", "d6_obb", "topology"))
    if not all(isinstance(field, Mapping) for field in (volume, area, obb, topology)):
        return None
    if volume.get("volume_available") is not True or topology.get("is_open_shell") is not False:
        return None
    dims = obb.get("dims_sorted_mm")
    if not isinstance(dims, list) or len(dims) != 3:
        return None
    values = (volume.get("volume_mm3"), area.get("total_area_mm2"), *dims)
    if all(type(value) in (int, float) and isfinite(value) and value > 0 for value in values):
        return values
    return None


def _p2a_estimate(query, candidate, alignment, mirror_ran):
    right = _invariants(candidate)
    comparable = query is not None and right is not None
    mismatch = []
    obb_near_equal = None
    if comparable:
        from app.compare.scoring import _relative

        # 相邻边相差不超过 20% 时，估算仅使用轴无关的体积与面积；实际保护方案待 Step 2 校准。
        obb_near_equal = any(_relative(a, b) <= _INVARIANT_TOL for dims in (query[2:], right[2:])
                             for a, b in zip(dims, dims[1:]))
        fields = ("volume_mm3", "total_area_mm2", "obb_long_mm", "obb_mid_mm", "obb_short_mm")
        if obb_near_equal:
            fields = fields[:2]
        mismatch = [name for name, a, b in zip(fields, query, right) if _relative(a, b) > _INVARIANT_TOL]
    eligible = bool(mismatch) and alignment["accepted_poses"] == 0 and not alignment["disagreements"]
    return {
        "comparable": comparable, "near_equal_obb": obb_near_equal, "mismatch_fields": mismatch,
        "eligible_by_invariants_and_gate": eligible, "estimated_avoidable": eligible and mirror_ran,
    }


def _measure_ranked(data, timings):
    from app.compare.ranking import rank_candidates
    from app.compare.rule import ComparisonRule
    from app.compare.worker import _load_mesh
    from app.geometry_engine import alignment_d5 as d5

    started = perf_counter()
    query_payload = data["query_payload"]
    query_mesh = _load_mesh(Path(data["query_mesh"]), with_samples=True)
    if query_mesh is None:
        raise ValueError("查询网格无效")
    query = d5.prepare_surface(query_mesh, query_payload)
    timings["query_npz_and_surface_s"] = perf_counter() - started
    query_invariants = _invariants(query_payload)
    rule = ComparisonRule.model_validate(data["rule"])
    original_closest = type(query).closest
    original_trials = d5._trials
    rows = {}
    closest_s = 0.0
    closest_calls = 0
    mirror_ran = False

    def timed_closest(surface, points):
        nonlocal closest_s, closest_calls
        started = perf_counter()
        try:
            return original_closest(surface, points)
        finally:
            closest_s += perf_counter() - started
            closest_calls += 1

    def observe_trials(query_surface, candidate_surface, limits, *, reflect):
        nonlocal mirror_ran
        mirror_ran |= reflect
        return original_trials(query_surface, candidate_surface, limits, reflect=reflect)

    def refine(candidate):
        nonlocal closest_s, closest_calls, mirror_ran
        model_id = candidate["model_id"]
        payload = candidate["feature_payload"]
        started = perf_counter()
        mesh = _load_mesh(Path(candidate["mesh_path"]), with_samples=True)
        if mesh is None:
            return _candidate_error(rows, model_id, "ERR_COMPARE_CANDIDATE_MESH")
        try:
            surface = d5.prepare_surface(mesh, payload)
            preparation_s = perf_counter() - started
            closest_s, closest_calls, mirror_ran = 0.0, 0, False
            started = perf_counter()
            alignment = d5.align_surfaces(query, surface, rule.safety)
            align_s = perf_counter() - started
        except (ValueError, TypeError) as exc:
            return _candidate_error(rows, model_id, "ERR_COMPARE_CANDIDATE_GEOMETRY", type(exc).__name__)
        rows[model_id] = {
            **{field: alignment[field] for field in _SNAPSHOT_FIELDS if field != "disagreement_count"},
            "disagreement_count": len(alignment["disagreements"]), "mesh_faces": len(mesh.faces),
            "mirror_diagnostic": alignment["mirror_diagnostic"], "mirror_ran": mirror_ran,
            "mirror_skip_reason": alignment.get("mirror_skip_reason"),
            "p2a_estimate": _p2a_estimate(query_invariants, payload, alignment, mirror_ran),
            "timings": {"npz_and_surface_s": preparation_s, "align_s": align_s, "closest_s": closest_s,
                        "python_residual_s": align_s - closest_s, "closest_calls": closest_calls},
        }
        return alignment

    def record_rough_ranking(done, _planned):
        # 生产排序在评分及排序全部结束后、第一次精排前报告进度 0。
        if done == 0:
            timings["rough_ranking_s"] = perf_counter() - rank_started

    # 只在隔离的基准子进程内计时，保留生产代码中的最近点调用和镜像分支。
    with patch.object(type(query), "closest", timed_closest), patch.object(d5, "_trials", observe_trials):
        rank_started = perf_counter()
        ranking = rank_candidates(query_payload, data["candidates"], rule, top_n=data["top_n"],
                                  budget=data["budget"], refine=refine, on_progress=record_rough_ranking)
        timings["ranking_total_s"] = perf_counter() - rank_started
    for row in ranking["needs_review"]:
        if row["model_id"] not in rows:
            _candidate_error(rows, row["model_id"], row["review_reason"])
    for model_id in ranking["pruned_model_ids"] + ranking["truncated_model_ids"]:
        _candidate_error(rows, model_id, "ERR_BENCHMARK_CANDIDATE_NOT_REFINED")
    return {
        "candidates": [{"model_id": model_id, **row} for model_id, row in sorted(rows.items())],
        "ranking": {
            **{field: ranking[field] for field in ("termination", "refined_count")},
            "reliable_model_ids": [row["model_id"] for row in ranking["results"]],
            "review_model_ids": [row["model_id"] for row in ranking["needs_review"]],
        },
    }


def _candidate_error(rows, model_id, reason, detail=None):
    alignment = {"needs_review": True, "review_reason": reason, "transform_mm": None, "scene_matrix": None}
    rows[model_id] = {**dict.fromkeys(_SNAPSHOT_FIELDS), **alignment, "error": detail or reason}
    return alignment


def _compute(work, dispatched_at, output):
    arrived = monotonic()
    os.environ.pop("STEP_PLATFORM_DATABASE_URL", None)
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    # 主模块只载入标准库，让子进程的数值与平台依赖归入实际冷启动计时。
    from app.compare import ranking  # noqa: F401
    from app.geometry_engine import alignment_d5  # noqa: F401

    imported = monotonic()
    timings = {"spawn_s": arrived - dispatched_at, "compute_import_s": imported - arrived,
               "spawn_and_import_s": imported - dispatched_at}
    started = perf_counter()
    raw = work.read_text(encoding="utf-8")
    timings["ranking_read_s"] = perf_counter() - started
    started = perf_counter()
    data = json.loads(raw)
    timings["ranking_deserialize_s"] = perf_counter() - started
    result = _measure_ranked(data, timings)
    output.write_text(json.dumps({**result, "timings": timings}, allow_nan=False), encoding="utf-8")


def _summarize(rows):
    measured = [row for row in rows if "timings" in row]
    mirror_runs = sum(row["mirror_ran"] for row in measured)
    mirror_skipped = sum(row["mirror_skip_reason"] == "INVARIANT_MISMATCH" for row in measured)
    estimates = [row["p2a_estimate"] for row in measured]
    avoidable = sum(item["estimated_avoidable"] for item in estimates)
    per_candidate = [row["timings"]["align_s"] for row in measured]
    return {
        "measured_count": len(measured), "error_count": len(rows) - len(measured),
        "align_median_s": median(per_candidate) if measured else None,
        "align_max_s": max(per_candidate, default=None),
        "totals": {key: sum(row["timings"][key] for row in measured)
                   for key in ("npz_and_surface_s", "align_s", "closest_s", "python_residual_s", "closest_calls")},
        "p2a_estimate": {
            "relative_tolerance": _INVARIANT_TOL, "near_equal_obb_relative_tolerance": _INVARIANT_TOL,
            "comparable_pairs": sum(item["comparable"] for item in estimates),
            "mirror_runs": mirror_runs, "estimated_avoidable_runs": avoidable, "actual_skips": mirror_skipped,
            "fraction_of_measured_pairs": avoidable / len(measured) if measured else None,
            "fraction_of_actual_mirror_runs": avoidable / mirror_runs if mirror_runs else None,
        },
    }


def _equivalent(before, after):
    if type(before) is not type(after):
        return False
    if isinstance(after, dict):
        return before.keys() == after.keys() and all(_equivalent(before[key], after[key]) for key in after)
    if isinstance(after, list):
        return len(before) == len(after) and all(_equivalent(a, b) for a, b in zip(before, after))
    if isinstance(after, float):
        return abs(before - after) <= _MATRIX_TOL
    return before == after


def _finite_number(value):
    return type(value) is int or (type(value) is float and isfinite(value))


def _validate_candidate_snapshot(row):
    if not isinstance(row, dict) or type(row.get("model_id")) is not int or row["model_id"] <= 0:
        raise ValueError("候选快照缺少有效的模型 ID")
    if (not all(field in row for field in _SNAPSHOT_FIELDS)
            or type(row["needs_review"]) is not bool
            or (row["review_reason"] is not None and not isinstance(row["review_reason"], str))
            or any(type(row[field]) is not int or row[field] < 0
                   for field in ("unique_poses", "accepted_poses", "disagreement_count"))):
        raise ValueError(f"模型 {row['model_id']} 的判定快照不完整")
    overall = row["overall"]
    for direction in ("candidate_to_query", "query_to_candidate"):
        stats = overall.get(direction) if isinstance(overall, dict) else None
        if not isinstance(stats, dict) or not all(_finite_number(stats.get(key))
                                                 for key in ("count", "rms_mm", "p95_mm", "max_mm")):
            raise ValueError(f"模型 {row['model_id']} 缺少有效的双向距离统计")
    for field in ("transform_mm", "scene_matrix"):
        matrix = row[field]
        if matrix is not None and (
            not isinstance(matrix, list) or len(matrix) != 4
            or any(not isinstance(line, list) or len(line) != 4 or not all(map(_finite_number, line))
                   for line in matrix)
        ):
            raise ValueError(f"模型 {row['model_id']} 的 {field} 不是有效的 4×4 矩阵")


def _reject_json_constant(value):
    raise ValueError(f"JSON 含非法数值 {value}")


def _load_baseline(path):
    # 由字节解码，兼容 PowerShell 5.1 重定向留下的 UTF-16 BOM 和既有 UTF-8 报告。
    report = json.loads(path.read_bytes(), parse_constant=_reject_json_constant)
    if (not isinstance(report, dict) or type(report.get("schema_version")) is not int
            or report["schema_version"] != _REPORT_SCHEMA_VERSION):
        raise ValueError("报告格式或版本不受支持")
    inputs, candidates, summary, ranking = (report.get(key) for key in ("input", "candidates", "summary", "ranking"))
    if (not isinstance(inputs, dict) or not isinstance(inputs.get("rule"), dict)
            or any(type(inputs.get(key)) is not int or inputs[key] <= 0
                   for key in ("enterprise_id", "candidate_count", "rule_id"))
            or any(not isinstance(inputs.get(key), str) or not inputs[key] for key in (
                "feature_version", "query_name", "query_sha256", "candidate_sha256", "rule_version",
            ))):
        raise ValueError("缺少有效的输入及规则快照")
    if (not isinstance(candidates, list) or len(candidates) != inputs["candidate_count"]
            or not isinstance(summary, dict) or type(summary.get("error_count")) is not int
            or summary["error_count"] != 0):
        raise ValueError("基线报告缺少完整的逐件测量")
    for row in candidates:
        _validate_candidate_snapshot(row)
    if len({row["model_id"] for row in candidates}) != len(candidates):
        raise ValueError("候选快照含重复模型 ID")
    if (not isinstance(ranking, dict) or not isinstance(ranking.get("termination"), str)
            or type(ranking.get("refined_count")) is not int or ranking["refined_count"] != len(candidates)
            or any(not isinstance(ranking.get(key), list) or any(type(model_id) is not int for model_id in ranking[key])
                   for key in ("reliable_model_ids", "review_model_ids"))):
        raise ValueError("缺少完整的榜单快照")
    return report


def _compare_reports(baseline, report):
    if baseline["schema_version"] != report["schema_version"] or baseline["input"] != report["input"]:
        raise ValueError("基线报告的格式或查询件、候选、特征或规则快照不同")
    previous = {row["model_id"]: row for row in baseline["candidates"]}
    current = {row["model_id"]: row for row in report["candidates"]}
    if previous.keys() != current.keys() or baseline["summary"]["error_count"] or report["summary"]["error_count"]:
        raise ValueError("基线或本次报告缺少完整的逐件测量")
    changes = []
    for model_id, row in current.items():
        fields = [field for field in _SNAPSHOT_FIELDS if not _equivalent(previous[model_id][field], row[field])]
        if fields:
            changes.append({"model_id": model_id, "fields": fields})
    return {"absolute_tolerance": _MATRIX_TOL, "changed_candidates": changes,
            "ranking_equal": baseline["ranking"] == report["ranking"]}


def _run(args, source):
    from app.compare.worker import _supervise
    from app.config import Settings
    from app.geometry_engine.worker_runner import OcctPool

    overall_started = perf_counter()
    settings = Settings()
    vault = (args.vault or Path(settings.model_vault or _DEFAULT_VAULT)).resolve(strict=True)
    if args.output is not None and args.output.is_relative_to(vault):
        raise ValueError("报告输出路径须位于模型存储目录之外")
    started = perf_counter()
    snapshot, candidates = _snapshot_inputs(settings, vault, args.enterprise_id, args.model_id)
    timings = {"database_snapshot_and_paths_s": perf_counter() - started}
    version = snapshot["feature_version"]
    count = len(candidates)
    # 全量基准要逐件做配准，因此覆盖名额和两级预算，并关闭规则中的固定最低分。
    rule = dict(snapshot["rule"], max_refine_k=count)
    rule.pop("min_reliable_score", None)
    with TemporaryDirectory(prefix="step-d5-benchmark-") as directory, OcctPool(
        settings.parse_limits(), workers=1, timeout=settings.occt_parse_timeout, recycle_after=2,
    ) as pool:
        folder = Path(directory)
        mesh = folder / "query.npz"
        for mode in ("cold", "warm"):
            started = perf_counter()
            query_payload = pool.extract_features(source, feature_version=version, mesh_target=mesh)
            timings[f"query_occt_{mode}_s"] = perf_counter() - started

        work = folder / "ranking.json"
        started = perf_counter()
        serialized = json.dumps({
            "query_payload": query_payload, "query_mesh": str(mesh), "candidates": candidates, "rule": rule,
            "top_n": count, "budget": count, "progress_file": None,
        }, allow_nan=False)
        timings["ranking_serialize_s"] = perf_counter() - started
        started = perf_counter()
        work.write_text(serialized, encoding="utf-8")
        timings["ranking_write_s"] = perf_counter() - started
        ranking_bytes = work.stat().st_size
        dispatched = monotonic()
        result = _supervise(_compute, (work, dispatched), dispatched + args.timeout, folder / "result.json")
        timings["compute_round_trip_s"] = monotonic() - dispatched
    timings["benchmark_total_s"] = perf_counter() - overall_started

    # 指纹独立于计时，报告仅保存内容标识与模型 ID，避免外露库路径和原始特征。
    fingerprint = sha256()
    for candidate in candidates:
        entry = {"model_id": candidate["model_id"], "feature_payload": candidate["feature_payload"],
                 "mesh_sha256": _digest(Path(candidate["mesh_path"]))}
        fingerprint.update(json.dumps(entry, sort_keys=True, allow_nan=False).encode("utf-8"))
        fingerprint.update(b"\n")
    return {
        "schema_version": _REPORT_SCHEMA_VERSION, "platform": sys.platform, "python": sys.version.split()[0],
        "input": {"enterprise_id": args.enterprise_id, "feature_version": version, "candidate_count": count,
                  "query_name": source.name, "query_sha256": _digest(source), "candidate_sha256": fingerprint.hexdigest(),
                  "rule_id": snapshot["rule_id"], "rule_version": snapshot["version"], "rule": rule},
        "ranking_json_bytes": ranking_bytes, **result, "timings": {**timings, **result["timings"]},
        "summary": _summarize(result["candidates"]),
    }


def _write_report(path, report):
    serialized = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if path is None:
        sys.stdout.write(serialized)
        return
    # 同目录写完再替换，避免写入失败时留下半份报告或破坏原报告。
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", newline="\n", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(serialized)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> int:
    """解析命令行，无函数参数。输出 JSON，成功返回 0，判定变化或候选错误返回 1。

    输入、数据库或计算进程故障以退出码 2 结束，其他意外异常向上传播。
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query-step", required=True, type=Path, help="本地查询 STEP 原件")
    parser.add_argument("--enterprise-id", required=True, type=int, help="已入库候选所属企业 ID")
    parser.add_argument("--vault", type=Path, help="存储根目录，默认使用平台环境配置或本地 Deploy/vault")
    parser.add_argument("--model-id", type=int, action="append", help="可重复指定候选 ID，默认逐件验证该企业全量")
    parser.add_argument("--timeout", type=int, default=300, help="基准计算子进程时限（秒）")
    parser.add_argument("--baseline", type=Path, help="同输入的旧版 JSON 报告，逐件比较判定与距离、矩阵")
    parser.add_argument("--output", type=Path, help="直接写入无 BOM 的 UTF-8 JSON，省略时输出到标准输出")
    args = parser.parse_args()
    if args.enterprise_id < 1 or args.timeout < 1 or any(model_id < 1 for model_id in args.model_id or []):
        parser.error("企业 ID、候选 ID 与时限必须为正整数")
    baseline = None
    if args.baseline is not None:
        try:
            baseline = _load_baseline(args.baseline)
        except (OSError, ValueError, RecursionError) as exc:
            parser.exit(2, f"基线报告读取或校验失败：{exc}\n")
    if not os.getenv("STEP_PLATFORM_DATABASE_URL"):
        parser.error("请通过 STEP_PLATFORM_DATABASE_URL 指定有读取权限的 PostgreSQL 连接")

    from sqlalchemy.exc import SQLAlchemyError

    from app.compare.worker import CompareTaskError
    from app.geometry_engine.step_input import StepError

    try:
        source = args.query_step.resolve(strict=True)
        if not source.is_file() or source.suffix.lower() not in {".step", ".stp"}:
            raise ValueError("查询输入须为 .step 或 .stp 文件")
        if args.output is not None:
            args.output = args.output.resolve()
            if args.output == source or args.output.is_dir() or not args.output.parent.is_dir():
                raise ValueError("报告输出须指向现有目录中的文件，并与查询 STEP 路径不同")
        report = _run(args, source)
        changed = False
        if baseline is not None:
            comparison = _compare_reports(baseline, report)
            report["comparison"] = comparison
            changed = bool(comparison["changed_candidates"]) or not comparison["ranking_equal"]
        _write_report(args.output, report)
        return int(changed or report["summary"]["error_count"] > 0)
    except SQLAlchemyError:
        parser.exit(2, "基准失败：无法读取 PostgreSQL 快照，请检查连接、读取权限与表结构。\n")
    except (CompareTaskError, StepError, OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"基准失败：{exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
