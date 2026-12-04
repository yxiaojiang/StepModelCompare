"""为对比任务记录低于可靠榜最低分的候选数，依赖 Alembic 管理升级和回滚。"""

from alembic import op
import sqlalchemy as sa

revision = "0005_compare_job_below_min_score"
down_revision = "0004_registration_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """添加可空非负计数列，历史任务保留空值，数据库异常向上传播。"""
    # 列级约束随列增删，SQLite 也无需重建被结果与预占外键引用的任务表。
    op.add_column("compare_jobs", sa.Column(
        "below_min_score_count", sa.Integer(),
        sa.CheckConstraint("below_min_score_count >= 0", name="ck_compare_jobs_below_min_score_count"),
        nullable=True,
    ))


def downgrade() -> None:
    """移除计数约束和列，保留任务与结果行，数据库异常向上传播。"""
    op.drop_column("compare_jobs", "below_min_score_count")
