"""Revision ID: classification_jobs_table

Adds classification_jobs for async classify tracking.

Revision ID: a1b2c3d4e5f6
Revises: 419bb646d876
Create Date: 2026-04-28

"""

from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e5f6"
down_revision = "419bb646d876"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "classification_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("trigger_source", sa.String(length=16), server_default=sa.text("'cli'"), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("scan_all", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("row_limit", sa.Integer(), nullable=True),
        sa.Column("email_id", sa.Integer(), nullable=True),
        sa.Column("dry_run", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("reclassify", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("classify_only", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("provider_override", sa.Text(), nullable=True),
        sa.Column("model_override", sa.Text(), nullable=True),
        sa.Column("emails_total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("emails_processed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("emails_succeeded", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("emails_failed", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("embeddings_created", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("embedding_errors", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("rule_matches", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_classification_jobs_status_created",
        "classification_jobs",
        ["status", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_classification_jobs_status_created", table_name="classification_jobs")
    op.drop_table("classification_jobs")
