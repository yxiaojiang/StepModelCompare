"""按保留期清理查询卷原件和预览。依赖后端配置及 PostgreSQL，只处理后端生成的查询路径。"""

import argparse
from itertools import batched
from os import stat_result
from datetime import timedelta
from pathlib import Path
import re
import stat
from typing import NamedTuple

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.db.models import CompareJob, Model, ModelFeature
from app.db.query_storage import lock_query_storage
from app.db.session import build_engine


_FOLDER = re.compile(r"(?:enterprise|user)-[1-9][0-9]*")
_FILE = re.compile(r"[0-9a-f]{32}\.(?:stp|step|glb)")


class _Candidate(NamedTuple):
    """保存扫描时的路径与文件身份，进入清理事务后逐项复核。"""

    path: Path
    info: stat_result


def _stat(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return None
    return info


def _directory(path):
    info = _stat(path)
    return info is not None and stat.S_ISDIR(info.st_mode)


def _candidates(queries, cutoff):
    if not _directory(queries):
        return
    for folder in queries.iterdir():
        if not _FOLDER.fullmatch(folder.name) or not _directory(folder):
            continue
        for path in folder.iterdir():
            if not _FILE.fullmatch(path.name):
                continue
            info = _stat(path)
            if info and stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_mtime <= cutoff:
                yield _Candidate(path, info)


def _protected(connection, keys, cutoff):
    sources = {Path(key).with_suffix(ext).as_posix() for key in keys for ext in (".step", ".stp")}
    jobs = connection.execute(select(CompareJob.query_storage_path).where(
        CompareJob.query_storage_path.in_(sources),
        (~CompareJob.status.in_(("DONE", "FAILED"))) | CompareJob.finished_at.is_(None)
        | (CompareJob.finished_at > cutoff),
    )).scalars()
    protected = {Path(key).with_suffix("").as_posix() for key in jobs}
    for column in (Model.storage_path, ModelFeature.glb_path):
        protected.update(connection.execute(select(column).where(column.in_(keys))).scalars())
    return protected


def _clean_batch(engine, root, candidates, cutoff, apply):
    keys = [entry.path.relative_to(root).as_posix() for entry in candidates]
    count = 0
    with engine.begin() as connection:
        if not lock_query_storage(connection, writer=False):
            return None
        protected = _protected(connection, keys, cutoff)
        for key, entry in zip(keys, candidates, strict=True):
            if key in protected or Path(key).with_suffix("").as_posix() in protected:
                continue
            # 存储卷只应由服务账号写入。再次核对目录类型和文件身份，跳过链接、重建或变化的文件。
            if not _directory(entry.path.parent.parent) or not _directory(entry.path.parent):
                continue
            info = _stat(entry.path)
            if (info is None or info != entry.info or info.st_mtime_ns != entry.info.st_mtime_ns
                    or info.st_ctime_ns != entry.info.st_ctime_ns):
                continue
            if apply:
                entry.path.unlink()
            print(("已删除 " if apply else "可删除 ") + key)
            count += 1
    return count


def main() -> int:
    """解析保留天数和删除开关，默认干跑。成功返回 0，配置、连接或文件操作失败返回 1。"""
    parser = argparse.ArgumentParser(description="清理已超保留期的终结或孤立查询文件")
    parser.add_argument("--retention-days", type=int, default=30)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="仅列出可清理文件（默认）")
    mode.add_argument("--apply", action="store_true", help="执行清理")
    args = parser.parse_args()
    if not 1 <= args.retention_days <= 36500:
        parser.error("--retention-days 须为 1 至 36500")
    engine = None
    try:
        settings = Settings()
        if not settings.model_vault:
            raise ValueError("缺少存储卷")
        root = Path(settings.model_vault).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("无效存储卷")
        engine = build_engine(settings)
        if engine.dialect.name != "postgresql":
            raise ValueError("必须使用 PostgreSQL")
        engine = engine.execution_options(isolation_level="READ COMMITTED")
        with engine.connect() as connection:
            cutoff = connection.execute(select(func.clock_timestamp())).scalar_one() - timedelta(days=args.retention_days)
        count = 0
        skipped = 0
        for batch in batched(_candidates(root / "queries", cutoff.timestamp()), 100):
            result = _clean_batch(engine, root, batch, cutoff, args.apply)
            if result is None:
                skipped += len(batch)
            else:
                count += result
        print(f"{'已删除' if args.apply else '可删除'} {count} 个文件，因登记或清理事务占锁跳过 {skipped} 个文件。")
        return 0
    except (OSError, SQLAlchemyError, ValueError):
        print("查询文件清理中断，请检查存储卷、PostgreSQL 连接和已迁移的表。")
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
