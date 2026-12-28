"""Initial release catalogue schema."""

from alembic import op
import sqlalchemy as sa

revision = "20260713_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("products", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("product_key", sa.String(64), nullable=False), sa.Column("display_name", sa.String(160), nullable=False), sa.Column("is_active", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("product_key", name="uq_products_product_key"))
    op.create_table("release_channels", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("product_id", sa.Integer(), nullable=False), sa.Column("channel_key", sa.String(32), nullable=False), sa.Column("display_name", sa.String(160), nullable=False), sa.Column("is_active", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"), sa.UniqueConstraint("product_id", "channel_key", name="uq_release_channels_product_channel"), sa.UniqueConstraint("id", "product_id", name="uq_release_channels_id_product"))
    op.create_table("builds", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("product_id", sa.Integer(), nullable=False), sa.Column("channel_id", sa.Integer(), nullable=False), sa.Column("version", sa.String(64), nullable=False), sa.Column("display_version", sa.String(96), nullable=False), sa.Column("build_id", sa.String(128), nullable=False), sa.Column("minimum_launcher_version", sa.String(64), nullable=True), sa.Column("published_at", sa.DateTime(timezone=True), nullable=False), sa.Column("is_approved", sa.Boolean(), nullable=False), sa.Column("is_active", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"), sa.ForeignKeyConstraint(["channel_id", "product_id"], ["release_channels.id", "release_channels.product_id"], name="fk_builds_channel_product", ondelete="RESTRICT"), sa.UniqueConstraint("product_id", "build_id", name="uq_builds_product_build"))
    op.create_index("ix_builds_release_lookup", "builds", ["product_id", "channel_id", "is_approved", "is_active", "published_at"])
    op.create_table("packages", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("build_id", sa.Integer(), nullable=False), sa.Column("platform_key", sa.String(32), nullable=False), sa.Column("filename", sa.String(255), nullable=False), sa.Column("storage_key", sa.String(512), nullable=False), sa.Column("sha256", sa.String(64), nullable=False), sa.Column("size_bytes", sa.Integer(), nullable=False), sa.Column("content_type", sa.String(128), nullable=False), sa.Column("is_available", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.CheckConstraint("size_bytes >= 0", name="ck_packages_size_nonnegative"), sa.ForeignKeyConstraint(["build_id"], ["builds.id"], ondelete="RESTRICT"), sa.UniqueConstraint("build_id", "platform_key", name="uq_packages_build_platform"))


def downgrade() -> None:
    op.drop_table("packages")
    op.drop_index("ix_builds_release_lookup", table_name="builds")
    op.drop_table("builds")
    op.drop_table("release_channels")
    op.drop_table("products")
