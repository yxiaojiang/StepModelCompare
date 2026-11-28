"""读取和变更持久化注册开关。依赖 SQLAlchemy，开关行在注册与设置事务中充当并发守卫。"""

from sqlalchemy import func, select, update

from app.db.models import AuditLog, RegistrationSettings, User


class RegistrationDisabled(ValueError):
    """表示公开注册已关闭或默认开关尚未初始化。"""


def registration_enabled(connection, *, lock: bool = False) -> bool:
    """读取开关状态；lock 在账号注册事务内对设置行加共享锁，数据库读写异常向上传播。"""
    query = select(RegistrationSettings.public_registration_enabled).where(RegistrationSettings.id == 1)
    if lock:
        # 多个注册可并行写账号，关闭开关须等待在途账号提交，之后的注册则读到关闭。
        query = query.with_for_update(read=True)
    return bool(connection.execute(query).scalar_one_or_none())


def set_registration(engine, actor, enabled: bool) -> bool | None:
    """按管理员的实时身份设置开关并审计，返回设定状态；身份已失效返回 None。"""
    with engine.begin() as connection:
        previous = connection.execute(select(RegistrationSettings.public_registration_enabled)
                                      .where(RegistrationSettings.id == 1).with_for_update()).scalar_one()
        permitted = connection.execute(select(User.id).where(
            User.id == actor.user_id, User.role == "SYS_ADMIN", User.is_active.is_(True),
            User.auth_version == actor.auth_version, (User.locked_until.is_(None) | (User.locked_until <= func.now())),
        ).with_for_update(read=True)).scalar_one_or_none()
        if permitted is None:
            return None
        if previous != enabled:
            connection.execute(update(RegistrationSettings).where(RegistrationSettings.id == 1)
                               .values(public_registration_enabled=enabled))
            connection.execute(AuditLog.__table__.insert().values(
                actor_id=actor.user_id,
                action="PUBLIC_REGISTRATION_ENABLED" if enabled else "PUBLIC_REGISTRATION_DISABLED",
                target_type="registration_settings", target_id=1, detail_json={},
            ))
        return enabled
