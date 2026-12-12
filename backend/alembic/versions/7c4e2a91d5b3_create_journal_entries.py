"""Create journal_entries

Stores observers' own records of how the sky looked, each beside the
two numbers AstroCast gave for the same place and hour: the forecast
saved before the observation, and the score for the weather data
fetched when the entry was saved. Comparing them measures AstroCast's
accuracy.

The place is copied onto each row instead of referencing locations,
because clearing the search history deletes every location and the
journal must survive that. Both AstroCast numbers are frozen at saving
time, and scoring_version records which rules produced them.

The index on observed_at serves the list, which is newest observation
first.

Revision ID: 7c4e2a91d5b3
Revises: 3b8555bec648
Create Date: 2026-12-11 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '7c4e2a91d5b3'
down_revision: Union[str, Sequence[str], None] = '3b8555bec648'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the table and its index."""

    op.create_table(
        'journal_entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column(
            'place_name',
            sa.String(length=120),
            nullable=False,
        ),
        sa.Column(
            'region',
            sa.String(length=120),
            nullable=True,
        ),
        sa.Column(
            'country',
            sa.String(length=120),
            nullable=True,
        ),
        sa.Column(
            'latitude',
            sa.Numeric(precision=9, scale=6),
            nullable=False,
        ),
        sa.Column(
            'longitude',
            sa.Numeric(precision=9, scale=6),
            nullable=False,
        ),
        sa.Column(
            'timezone',
            sa.String(length=100),
            nullable=True,
        ),
        sa.Column(
            'observed_at',
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            'observed_local_time',
            sa.String(length=16),
            nullable=False,
        ),
        sa.Column(
            'observed_hour',
            sa.String(length=16),
            nullable=False,
        ),
        sa.Column(
            'observed_score',
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            'observed_rating',
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            'limits',
            postgresql.ARRAY(sa.String(length=20)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            'forecast_score',
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            'forecast_rating',
            sa.String(length=20),
            nullable=True,
        ),
        sa.Column(
            'forecast_retrieved_at',
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            'forecast_conditions',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            'weather_score',
            sa.Integer(),
            nullable=True,
        ),
        sa.Column(
            'weather_rating',
            sa.String(length=20),
            nullable=True,
        ),
        sa.Column(
            'weather_conditions',
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            'scoring_version',
            sa.String(length=20),
            nullable=False,
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.CheckConstraint(
            'observed_score IS NULL OR observed_score BETWEEN 0 AND 100',
            name=op.f('ck_journal_entries_observed_score_range'),
        ),
        sa.CheckConstraint(
            "observed_rating IN ('Excellent', 'Good', 'Okay', 'Poor', 'Bad')",
            name=op.f('ck_journal_entries_observed_rating_value'),
        ),
        sa.CheckConstraint(
            'forecast_score IS NULL OR forecast_score BETWEEN 0 AND 100',
            name=op.f('ck_journal_entries_forecast_score_range'),
        ),
        sa.CheckConstraint(
            'weather_score IS NULL OR weather_score BETWEEN 0 AND 100',
            name=op.f('ck_journal_entries_weather_score_range'),
        ),
        sa.PrimaryKeyConstraint(
            'id',
            name=op.f('pk_journal_entries'),
        ),
    )

    op.create_index(
        'ix_journal_entries_observed_at',
        'journal_entries',
        ['observed_at'],
        unique=False,
    )


def downgrade() -> None:
    """Drop the index, then the table."""

    op.drop_index(
        'ix_journal_entries_observed_at',
        table_name='journal_entries',
    )

    op.drop_table('journal_entries')
