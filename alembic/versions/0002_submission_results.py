"""per test case submission results

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-07 15:40:00
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "submission_result",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "submission_id",
            sa.Uuid(),
            sa.ForeignKey("submission.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("verdict", sa.String(10), nullable=False),
        sa.Column("time_ms", sa.Integer(), nullable=False),
    )
    op.create_index("ix_submission_result_submission_id", "submission_result", ["submission_id"])


def downgrade() -> None:
    op.drop_index("ix_submission_result_submission_id", table_name="submission_result")
    op.drop_table("submission_result")
