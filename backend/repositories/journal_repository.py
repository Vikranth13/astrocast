from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models.journal_entry import JournalEntry


def add_entry(
    db: Session,
    values: dict[str, Any],
) -> JournalEntry:
    entry = JournalEntry(
        **values
    )

    db.add(entry)

    return entry


def count_entries(
    db: Session,
) -> int:
    return db.scalar(
        select(
            func.count()
        ).select_from(
            JournalEntry
        )
    ) or 0


def list_entries(
    db: Session,
    limit: int,
    offset: int,
) -> list[JournalEntry]:
    """
    One page of entries, latest observation first.

    The id breaks ties, so two entries for the same moment keep a
    stable order from page to page.
    """

    statement = (
        select(
            JournalEntry
        )
        .order_by(
            JournalEntry.observed_at.desc(),
            JournalEntry.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(
        db.scalars(statement).all()
    )


def list_entries_for_version(
    db: Session,
    scoring_version: str,
) -> list[JournalEntry]:
    """
    Every entry whose AstroCast numbers came from one version of the
    scoring rules.
    """

    statement = (
        select(
            JournalEntry
        )
        .where(
            JournalEntry.scoring_version
            == scoring_version
        )
        .order_by(
            JournalEntry.observed_at,
            JournalEntry.id,
        )
    )

    return list(
        db.scalars(statement).all()
    )


def get_entry(
    db: Session,
    entry_id: int,
) -> JournalEntry | None:
    return db.get(
        JournalEntry,
        entry_id,
    )


def delete_entry(
    db: Session,
    entry: JournalEntry,
) -> None:
    db.delete(entry)
