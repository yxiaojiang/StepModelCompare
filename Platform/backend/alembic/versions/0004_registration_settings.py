"""持久化默认关闭的公开注册单例，回滚时移除该设置表。"""

from alembic import op
import sqlalchemy as sa

revision = "0004_registration_settings"
down_revision = "0003_compare_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建并初始化注册设置单例，数据库异常向上传播。"""
    table = op.create_table(
        "registration_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("public_registration_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint("id = 1", name="ck_registration_settings_singleton"),
    )
    op.bulk_insert(table, [{"id": 1, "public_registration_enabled": False}])


def downgrade() -> None:
    """删除注册开关表，保留已注册账号与审计，数据库异常向上传播。"""
    op.drop_table("registration_settings")
