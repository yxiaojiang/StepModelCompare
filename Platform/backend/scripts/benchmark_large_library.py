"""测量合成特征粗排、跨进程载荷与待复核发布。使用生产排序和仓储，几何回调为定值夹具。

仅访问显式指定的回环 PostgreSQL，在随机测试 schema 中写入合成数据，结束后清理。
FastAPI 探针仅监听本机，由独立进程发送请求，避免共享同一个 GIL 的客户端偏差。
"""

import argparse
from collections.abc import Mapping
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import multiprocessing as mp
import os
from pathlib import Path
import platform
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter, sleep
from uuid import uuid4

_BACKEND = Path(__file__).resolve().parents[1]
_VERSION = "1.0.0"
_SPAWN = mp.get_context("spawn")
_DIMENSION_FIELDS = {
    "D1": "d1_basic", "D2": "d2_volume", "D3": "d3_pmi", "D4": "d4_surface",
    "D6": "d6_obb", "D7": "d7_holes",
}
_GATE_FIELDS = {
    "d2_volume": ("volume_available", "volume_mm3"),
    "d4_surface": ("total_area_mm2",),
    "d6_obb": ("centroid_mm", "principal_axes", "dims_sorted_mm"),
    "topology": ("is_open_shell",),
    "cache_refs": ("glb_coord_matrix",),
}
_DEFAULT_WEIGHTS = {"D1": 10, "D2": 10, "D3": 10, "D4": 10, "D5": 40, "D6": 10, "D7": 10}


# ---- 合成特征与仅用于试验的传输投影 ----

def _feature(index, *, pmi):
    shift = round((index % 399) / 10, 1)
    dims = [120.0 + shift, 90.0, 20.0]
    holes = [6.0, 8.0 + shift / 10]
    return {
        "feature_version": _VERSION,
        "d1_basic": {
            "filename_stem": f"PLATE-{index:06d}",
            "product_names": [f"系列-{index % 400:03d}"],
            "materials": ["SUS304" if index % 7 else "AL6061"],
            "colors_layers": {"layers": ["主体", "加工"], "rgb_palette": ["#A0A0A0"]},
            "derived_params": {"obb_mm": dims, "hole_diameters_mm": holes},
        },
        "d2_volume": {"volume_available": True, "volume_mm3": 216000.0 + shift * 2100},
        "d3_pmi": {
            "has_pmi": pmi,
            "type_histogram": {"datum": 1, "dimensions.Size_Diameter": 2} if pmi else {},
            "numeric_values_mm": [*holes, 120.0] if pmi else [], "numeric_values_deg": [],
        },
        "d4_surface": {
            "total_area_mm2": 30000.0 + shift * 100, "type_area_ratio": {"plane": 0.92, "cylinder": 0.08},
            "merged_face_count": 10,
        },
        "d6_obb": {
            "dims_sorted_mm": dims, "centroid_mm": [60.0, 45.0, 10.0],
            "principal_axes": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        },
        "d7_holes": {"hole_count": 2, "diameters_sorted_mm": holes, "center_distances_sorted_mm": [30.0 + shift]},
        "topology": {"is_open_shell": False, "raw_face_count": 12, "solid_count": 1},
        "cache_refs": {
            "glb_coord_matrix": [[.001, 0, 0, 0], [0, 0, .001, 0], [0, -.001, 0, 0], [0, 0, 0, 1]],
            "sample_points_path": f"cache/enterprise-1/{index}/1.0.0/points.npz",
            "glb_path": f"cache/enterprise-1/{index}/1.0.0/preview.glb",
        },
    }


def _fixture(size, *, optional_only, directory):
    from app.compare.rule import ComparisonRule

    weights = {key: 100 if key == "D3" else 0 for key in _DEFAULT_WEIGHTS} if optional_only else _DEFAULT_WEIGHTS
    rule = ComparisonRule(weights=weights)
    return {
        "query_payload": _feature(0, pmi=not optional_only),
        "query_mesh": str(directory / "query.npz"), "progress_file": str(directory / "progress.json"),
        "candidates": [
            {"model_id": index, "mesh_path": str(directory / "cache" / "enterprise-1" / str(index)
                                                 / _VERSION / "points.npz"),
             "feature_payload": _feature(index, pmi=not optional_only and index % 3 != 0)}
            for index in range(1, size + 1)
        ],
        "rule": rule.model_dump(), "top_n": 5, "budget": 50,
    }


def _project_work(work):
    rule = work["rule"]
    weights = rule["weights"]
    full_fields = {field for dim, field in _DIMENSION_FIELDS.items() if weights[dim]}
    if weights["D3"] and rule["both_missing"] == "D3_TO_D7":
        # D7 原始权重为零仍可能接收 D3 权重，需保留孔证据及同一缺项口径。
        full_fields.add(_DIMENSION_FIELDS["D7"])

    def project(payload):
        if not isinstance(payload, Mapping):
            return payload
        result = {key: value for key, value in payload.items() if key in full_fields or key == "feature_version"}
        # 安全门禁独立于权重。主轴、场景矩阵和镜像诊断输入随工件保留。
        for key, fields in _GATE_FIELDS.items():
            if key in payload and key not in result:
                value = payload[key]
                result[key] = {field: value[field] for field in fields if field in value} if isinstance(
                    value, Mapping,
                ) else value
        return result

    return {
        **work, "query_payload": project(work["query_payload"]),
        "candidates": [dict(row, feature_payload=project(row["feature_payload"])) for row in work["candidates"]],
    }


# ---- 同一评分入口与冷启动子进程 ----

def _refine_fixture(candidate):
    # 固定的几何回调隔离粗排，同时让默认规则路径覆盖通过与未通过门禁的候选。
    model_id = candidate["model_id"]
    needs_review = model_id % 5 == 0
    error = 0.25 + (model_id % 4) * 0.15
    metrics = {"rms_mm": error, "p95_mm": error, "max_mm": error}
    return {
        "needs_review": needs_review, "review_reason": "ALIGNMENT_FAILED" if needs_review else None,
        "overall": {"candidate_to_query": metrics, "query_to_candidate": metrics},
    }


def _rank(work):
    from app.compare.ranking import rank_candidates
    from app.compare.rule import ComparisonRule

    rough_end = None

    def mark_rough_end(_done, _planned):
        nonlocal rough_end
        if rough_end is None:
            rough_end = perf_counter()

    rule = ComparisonRule.model_validate(work["rule"])
    start = perf_counter()
    result = rank_candidates(work["query_payload"], work["candidates"], rule, top_n=work["top_n"],
                             budget=work["budget"], refine=_refine_fixture, on_progress=mark_rough_end)
    return result, (start, rough_end)


def _rank_child(path, launched, sender):
    started = perf_counter()
    # 提前导入真实评分模块，将冷导入开销和其后的反序列化、粗排分开。
    from app.compare.ranking import rank_candidates as _entrypoint  # noqa: F401

    loaded = perf_counter()
    raw = path.read_text(encoding="utf-8")
    read = perf_counter()
    work = json.loads(raw)
    decoded = perf_counter()
    result, window = _rank(work)
    with sender:
        sender.send((result, window, {
            "spawn_s": started - launched, "import_s": loaded - started,
            "file_read_s": read - loaded, "deserialize_s": decoded - read,
        }))


@contextmanager
def _spawn_receiver(target, *args):
    receiver, sender = _SPAWN.Pipe(duplex=False)
    process = _SPAWN.Process(target=target, args=(*args, sender))
    with receiver, sender:
        process.start()
        sender.close()
        try:
            yield receiver
        finally:
            process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join()
            process.close()


def _receive(receiver):
    if not receiver.poll(180):
        raise RuntimeError("子进程 180 秒内未返回压测结果")
    return receiver.recv()


def _child_rank(work, path):
    start = perf_counter()
    encoded = json.dumps(work, allow_nan=False)
    serialized = perf_counter()
    size = path.write_text(encoded, encoding="utf-8")
    written = perf_counter()
    # UTF-8 下有中文特征，文件字节数不能用字符数代替。
    if size != len(encoded):
        raise RuntimeError("ranking.json 未完整写入")
    del encoded
    with _spawn_receiver(_rank_child, path, perf_counter()) as receiver:
        result, window, timing = _receive(receiver)
    timing.update(bytes=path.stat().st_size, serialize_s=serialized - start, write_s=written - serialized,
                  rough_s=window[1] - window[0])
    return result, window, timing


# ---- 同进程 FastAPI 探针与独立压测客户端 ----

@contextmanager
def _serve_probe():
    from fastapi import FastAPI
    import uvicorn

    app = FastAPI()

    @app.get("/probe")
    async def probe() -> dict:
        """以固定小 JSON 响应隔离事件循环调度延迟，此路由无数据库和业务鉴权。"""
        return {"ok": True}

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, lifespan="off"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = perf_counter() + 10
            while not server.started:
                if not thread.is_alive() or perf_counter() >= deadline:
                    raise RuntimeError("FastAPI 探针启动失败")
                sleep(.01)
            yield listener.getsockname()[1]
        finally:
            server.should_exit = True
            thread.join(timeout=5)


def _probe_client(port, ready, stopped, sender):
    with sender:
        connection = HTTPConnection("127.0.0.1", port, timeout=5)
        samples = []
        try:
            while not stopped.is_set():
                start = perf_counter()
                connection.request("GET", "/probe")
                response = connection.getresponse()
                if response.status != 200 or response.read() != b'{"ok":true}':
                    raise RuntimeError("FastAPI 探针响应异常")
                elapsed = perf_counter() - start
                samples.append((start, elapsed))
                ready.set()
                stopped.wait(max(0, .01 - elapsed))
        finally:
            connection.close()
        sender.send(samples)


def _probe_window(port, run):
    ready, stopped = _SPAWN.Event(), _SPAWN.Event()
    with _spawn_receiver(_probe_client, port, ready, stopped) as receiver:
        if not ready.wait(10):
            stopped.set()
            raise RuntimeError("独立探针客户端启动失败")
        try:
            result, window, timing = run()
        finally:
            stopped.set()
        samples = [elapsed for start, elapsed in _receive(receiver) if window[0] <= start <= window[1]]
    timing["probe_samples_s"] = samples
    return result, timing


def _idle():
    start = perf_counter()
    sleep(.75)
    return None, (start, perf_counter()), {}


def _main_rank(work):
    result, window = _rank(work)
    return result, window, {"rough_s": window[1] - window[0]}


def _ranking_trials(work, path, port, repeats):
    variants = {"full_child": [], "full_main": [], "projected_child": []}
    reference = None
    for repetition in range(repeats):
        sequence = ("full_child", "full_main", "projected_child")
        sequence = sequence[repetition % len(sequence):] + sequence[:repetition % len(sequence)]
        for variant in sequence:
            if variant == "full_child":
                result, timing = _probe_window(port, lambda: _child_rank(work, path))
            elif variant == "full_main":
                result, timing = _probe_window(port, lambda: _main_rank(work))
            else:
                start = perf_counter()
                projected = _project_work(work)
                duration = perf_counter() - start
                result, timing = _probe_window(port, lambda: _child_rank(projected, path))
                timing["projection_s"] = duration
                del projected
            variants[variant].append(timing)
            if reference is None:
                reference = result
            elif result != reference:
                different = [field for field in reference if reference[field] != result[field]]
                raise RuntimeError(f"{variant} 排序结果不等价：{different}")
    return reference, variants


# ---- PostgreSQL 发布与生产轮询 JSON ----

@contextmanager
def _isolated_database(raw_url):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.engine import make_url

    from app.config import Settings
    from app.db.session import build_engine

    base = make_url(raw_url)
    if base.drivername != "postgresql+psycopg" or base.host not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("STEP_PLATFORM_TEST_POSTGRES_URL 必须指向回环 PostgreSQL 测试实例")
    server = build_engine(Settings(database_url=raw_url))
    schema = f"step_benchmark_{uuid4().hex}"
    with server.begin() as connection:
        connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
    scoped_url = base.update_query_dict({"options": f"-csearch_path={schema} -cstatement_timeout=120000"})
    engine = build_engine(Settings(database_url=scoped_url.render_as_string(hide_password=False)))
    try:
        config = Config(str(_BACKEND / "alembic.ini"))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            version = connection.exec_driver_sql("SHOW server_version").scalar_one()
        yield engine, version
    finally:
        engine.dispose()
        with server.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        server.dispose()


def _seed_models(engine, size):
    from app.auth.cache import AuthCacheValue
    from app.db.models import Enterprise, Model, User

    username = "benchmark"
    with engine.begin() as connection:
        enterprise_id = connection.execute(Enterprise.__table__.insert().values(
            name="压测专用企业", code="benchmark", status="ACTIVE", storage_quota_mb=100,
        ).returning(Enterprise.id)).scalar_one()
        user_id = connection.execute(User.__table__.insert().values(
            username=username, password_hash="测试占位", role="ENT_USER", enterprise_id=enterprise_id,
        ).returning(User.id)).scalar_one()
        for start in range(1, size + 1, 1000):
            connection.execute(Model.__table__.insert(), [
                {"id": index, "enterprise_id": enterprise_id, "md5": f"{index:032x}",
                 "model_name": f"合成模型-{index:06d}", "original_filename": "fixture.step",
                 "file_size_bytes": 1, "storage_path": "fixture.step", "status": "APPROVED", "uploader_id": user_id}
                for index in range(start, min(size + 1, start + 1000))
            ])
    return AuthCacheValue(user_id, username, 1, "ENT_USER", enterprise_id, False)


def _publish_review(engine, actor, ranking):
    from sqlalchemy import event

    from app.db.models import CompareJob, CompareResult
    from app.repository.compare_history import read_comparison
    from app.repository.quota import commit_enterprise_results
    from app.workflow_api import _response

    rows = [
        {"model_id": row["model_id"], "rank": row.get("rank"), "similarity_score": row["similarity_score"],
         "needs_review": row["needs_review"], "review_reason": row["review_reason"],
         "breakdown_json": {"dimensions": row["breakdown"], "warnings": row["warnings"]},
         "align_matrix_json": (row.get("alignment") or {}).get("scene_matrix")}
        for row in ranking["needs_review"]
    ]
    with engine.begin() as connection:
        job_id = connection.execute(CompareJob.__table__.insert().values(
            user_id=actor.user_id, enterprise_id=actor.enterprise_id, source="WEB", status="RUNNING",
            query_storage_path="fixture.step", query_filename="fixture.step", query_md5="0" * 32,
            rule_version_snapshot={"version": "benchmark", "feature_version": _VERSION, "role": actor.role,
                                   "actor_enterprise_id": actor.enterprise_id, "auth_version": actor.auth_version},
        ).returning(CompareJob.id)).scalar_one()

    insert_sql = 0.

    def measure_start(_connection, _cursor, _statement, _params, context, _many):
        context._benchmark_started = perf_counter()

    def measure_end(_connection, _cursor, _statement, _params, context, _many):
        nonlocal insert_sql
        if context.isinsert and context.compiled.statement.table is CompareResult.__table__:
            insert_sql += perf_counter() - context._benchmark_started

    event.listen(engine, "before_cursor_execute", measure_start)
    event.listen(engine, "after_cursor_execute", measure_end)
    try:
        start = perf_counter()
        published = commit_enterprise_results(
            engine, job_id, rows, termination=ranking["termination"], max_untested_upper=ranking["max_untested_upper"],
            below_min_score_count=ranking["below_min_score_count"],
        )
        publication_s = perf_counter() - start
    finally:
        event.remove(engine, "before_cursor_execute", measure_start)
        event.remove(engine, "after_cursor_execute", measure_end)
    if not published:
        raise RuntimeError("合成对比任务未发布")

    start = perf_counter()
    body = read_comparison(engine, actor, job_id, "WEB")
    read_s = perf_counter() - start
    if body is None or body["status"] != "DONE" or len(body["needs_review_items"]) != len(rows):
        raise RuntimeError("待复核轮询结果与发布行数不一致")
    start = perf_counter()
    response = _response(body, f"/api/v1/compare/jobs/{job_id}")
    encode_s = perf_counter() - start
    return {
        "rows": len(rows), "insert_sql_s": insert_sql, "publish_with_commit_s": publication_s,
        "poll_read_and_format_s": read_s, "poll_encode_s": encode_s, "poll_bytes": len(response.body),
    }, response.body


def _run(args, db_url):
    report = {"platform": platform.platform(), "python": sys.version.split()[0], "repeats": args.repeats, "cases": []}
    with TemporaryDirectory(prefix="step-large-library-") as folder, _serve_probe() as port:
        directory = Path(folder)
        # 预热主进程的库导入与小样本，跨进程变体仍每次冷启动。
        _rank(_fixture(1, optional_only=False, directory=directory))
        _, idle = _probe_window(port, _idle)
        report["idle"] = idle
        for size in args.sizes:
            for optional_only in (False, True):
                scenario = "d3_missing" if optional_only else "default"
                work = _fixture(size, optional_only=optional_only, directory=directory)
                ranking, trials = _ranking_trials(work, directory / "ranking.json", port, args.repeats)
                del work
                case = {
                    "size": size, "scenario": scenario, "exact_equal": True, "trials": trials,
                    "ranking": {**{key: ranking[key] for key in (
                        "termination", "max_untested_upper", "refined_count", "below_min_score_count",
                    )}, "results": len(ranking["results"]), "needs_review": len(ranking["needs_review"])},
                }
                if optional_only:
                    if len(ranking["needs_review"]) != size or ranking["refined_count"] != 0:
                        raise RuntimeError("仅 D3 双方缺失夹具须全量进入待复核")
                    # 每种规模使用独立、真实迁移过的 schema；只把发布与轮询计入统计。
                    with _isolated_database(db_url) as (engine, version):
                        report["postgresql"] = version
                        actor = _seed_models(engine, size)
                        case["database"] = []
                        for _ in range(args.repeats):
                            metrics, body = _publish_review(engine, actor, ranking)
                            case["database"].append(metrics)
                        if args.poll_dir is not None:
                            (args.poll_dir / f"poll-{size}.json").write_bytes(body)
                report["cases"].append(case)
                print(f"{size} {scenario} 完成", file=sys.stderr, flush=True)
    return report


def main():
    """从命令行读取规模与重复次数，向指定文件或标准输出写 JSON。失败时抛异常并退出非零。"""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sizes", nargs="+", type=int, default=[3000, 30000])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, help="压测原始数据 JSON")
    parser.add_argument("--poll-dir", type=Path, help="现有目录，用于保留生产轮询 JSON 供浏览器复测")
    args = parser.parse_args()
    db_url = os.environ.get("STEP_PLATFORM_TEST_POSTGRES_URL")
    if not db_url:
        parser.error("请设置 STEP_PLATFORM_TEST_POSTGRES_URL 指向隔离回环 PostgreSQL")
    if min(args.sizes) < 1 or args.repeats < 1:
        parser.error("规模与重复次数须为正数")
    if args.poll_dir is not None and not args.poll_dir.is_dir():
        parser.error("--poll-dir 须指向现有目录")
    report = _run(args, db_url)
    output = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if args.output is None:
        sys.stdout.write(output)
    else:
        args.output.write_text(output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(_BACKEND))
    raise SystemExit(main())
