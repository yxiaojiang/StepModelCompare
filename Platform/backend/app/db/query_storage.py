"""协调 PostgreSQL 上的查询文件登记与保留期清理。锁随调用方事务结束释放。"""

from sqlalchemy import func, select
from sqlalchemy.engine import Connection


_QUERY_STORAGE_LOCK = 781_340_024


def lock_query_storage(connection: Connection, *, writer: bool) -> bool:
    """登记原件时取得共享锁，清理时尝试独占锁，已占用返回 False。数据库错误向上传播。"""
    if writer:
        connection.execute(select(func.pg_advisory_xact_lock_shared(_QUERY_STORAGE_LOCK)))
        return True
    return connection.execute(select(func.pg_try_advisory_xact_lock(_QUERY_STORAGE_LOCK))).scalar_one()
