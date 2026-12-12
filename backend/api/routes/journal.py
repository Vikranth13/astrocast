from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
from schemas.errors import ErrorResponse
from schemas.journal import (
    JournalAccuracyResponse,
    JournalDeleteResponse,
    JournalEntry,
    JournalEntryCreate,
    JournalEntryListResponse,
)
from services.journal_service import (
    create_journal_entry,
    delete_journal_entry,
    get_journal_accuracy,
    list_journal_entries,
)


router = APIRouter(
    prefix="/api/journal",
    tags=["journal"],
)


JOURNAL_UNAVAILABLE_RESPONSE = {
    503: {
        "model": ErrorResponse,
        "description": (
            "The database could not be reached."
        ),
    },
}


@router.post(
    "/entries",
    status_code=201,
    response_model=JournalEntry,
    responses={
        404: {
            "model": ErrorResponse,
            "description": (
                "No location matches the city."
            ),
        },
        422: {
            "model": ErrorResponse,
            "description": (
                "The entry is invalid: a field broke its "
                "rule, both or neither of score and rating "
                "were given, or the time is in the future "
                "or more than 30 days ago."
            ),
        },
        502: {
            "model": ErrorResponse,
            "description": (
                "Open-Meteo could not be reached. Nothing "
                "was saved."
            ),
        },
        **JOURNAL_UNAVAILABLE_RESPONSE,
    },
    summary="Add a journal entry",
)
def add_journal_entry(
    entry: JournalEntryCreate,
    db: Session = Depends(get_db),
):
    """
    Record how the sky looked at a place and local time, as a score or
    a rating, and save it beside AstroCast's two numbers for that hour:
    the latest forecast saved before the observation, if a search
    covered the hour, and AstroCast's score for the latest weather data,
    fetched now.

    The comparison is frozen when the entry is saved. Nothing is saved
    if any step fails.
    """

    return create_journal_entry(
        db=db,
        request=entry,
    )


@router.get(
    "/entries",
    response_model=JournalEntryListResponse,
    responses=JOURNAL_UNAVAILABLE_RESPONSE,
    summary="List journal entries",
)
def journal_entries(
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
        description=(
            "Maximum entries to return, latest "
            "observation first."
        ),
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description=(
            "Entries to skip, for paging."
        ),
    ),
    db: Session = Depends(get_db),
):
    """
    Return one page of entries with the total. There are no user
    accounts, so the journal is shared by everyone using this backend.
    """

    return list_journal_entries(
        db=db,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/accuracy",
    response_model=JournalAccuracyResponse,
    responses=JOURNAL_UNAVAILABLE_RESPONSE,
    summary="Measure AstroCast against the journal",
)
def journal_accuracy(
    db: Session = Depends(get_db),
):
    """
    Compare observers' ratings with AstroCast's forecasts and with its
    rescored hours, for entries scored under the current rules.
    """

    return get_journal_accuracy(
        db=db,
    )


@router.delete(
    "/entries/{entry_id}",
    response_model=JournalDeleteResponse,
    responses={
        404: {
            "model": ErrorResponse,
            "description": (
                "No journal entry has this id."
            ),
        },
        **JOURNAL_UNAVAILABLE_RESPONSE,
    },
    summary="Delete a journal entry",
)
def remove_journal_entry(
    entry_id: int,
    db: Session = Depends(get_db),
):
    """
    Delete one entry. This cannot be undone, and like the other
    history routes it is not authenticated.
    """

    return delete_journal_entry(
        db=db,
        entry_id=entry_id,
    )
