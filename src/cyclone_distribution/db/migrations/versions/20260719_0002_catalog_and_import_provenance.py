"""Add required platforms and package import provenance."""

from alembic import op
import sqlalchemy as sa

revision = "20260719_0002"
down_revision = "20260713_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "release_channel_platforms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("channel_id", sa.Integer(), nullable=False),
        sa.Column("platform_key", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["channel_id"], ["release_channels.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint(
            "channel_id", "platform_key", name="uq_channel_platforms_channel_platform"
        ),
    )
    op.create_table(
        "package_imports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("repository", sa.String(255), nullable=False),
        sa.Column("workflow_run_id", sa.String(64), nullable=False),
        sa.Column("workflow_name", sa.String(255), nullable=False),
        sa.Column("artifact_id", sa.String(64), nullable=False),
        sa.Column("artifact_name", sa.String(255), nullable=False),
        sa.Column("source_revision", sa.String(64), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["package_id"], ["packages.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("package_id", name="uq_package_imports_package"),
        sa.UniqueConstraint(
            "provider", "repository", "artifact_id", name="uq_package_imports_provider_artifact"
        ),
    )


def downgrade() -> None:
    op.drop_table("package_imports")
    op.drop_table("release_channel_platforms")
