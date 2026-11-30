"""rights-ledger v0.1.2 workbench

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assets",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("thumb", sa.String(160), nullable=False),
        sa.Column("source_note", sa.String(240), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "rights_evidence",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("asset_id", sa.String(24), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("document_version", sa.String(80), nullable=False),
        sa.Column("page", sa.String(24), nullable=False),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("full_text", sa.Text(), nullable=False),
        sa.Column("original_filename", sa.String(200), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("captured_at", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rights_evidence_asset_id", "rights_evidence", ["asset_id"])
    op.create_table(
        "rights_terms",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("asset_id", sa.String(24), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("evidence_id", sa.String(24), sa.ForeignKey("rights_evidence.id"), nullable=True),
        sa.Column("license_start", sa.Date(), nullable=True),
        sa.Column("expiry", sa.Date(), nullable=True),
        sa.Column("allowed_channels", sa.JSON(), nullable=False),
        sa.Column("credit", sa.String(160), nullable=False),
        sa.Column("territory", sa.String(120), nullable=False),
        sa.Column("restrictions", sa.Text(), nullable=False),
        sa.Column("ambiguity_note", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rights_terms_asset_id", "rights_terms", ["asset_id"], unique=True)
    op.create_table(
        "release_plans",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("release_date", sa.Date(), nullable=False),
        sa.Column("owner", sa.String(80), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "plan_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("plan_id", sa.String(24), sa.ForeignKey("release_plans.id"), nullable=False),
        sa.Column("asset_id", sa.String(24), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("placement", sa.String(160), nullable=False),
        sa.UniqueConstraint("plan_id", "asset_id", "channel", name="uq_plan_asset_channel"),
    )
    op.create_index("ix_plan_items_plan_id", "plan_items", ["plan_id"])
    op.create_index("ix_plan_items_asset_id", "plan_items", ["asset_id"])
    op.create_index("ix_plan_items_channel", "plan_items", ["channel"])
    op.create_table(
        "release_checks",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("plan_id", sa.String(24), sa.ForeignKey("release_plans.id"), nullable=False),
        sa.Column("plan_revision", sa.Integer(), nullable=False),
        sa.Column("checked_at", sa.String(40), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("counts", sa.JSON(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
    )
    op.create_index("ix_release_checks_plan_id", "release_checks", ["plan_id"])
    op.create_table(
        "assistant_drafts",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("assistant_drafts")
    op.drop_table("release_checks")
    op.drop_table("plan_items")
    op.drop_table("release_plans")
    op.drop_table("rights_terms")
    op.drop_table("rights_evidence")
    op.drop_table("assets")
