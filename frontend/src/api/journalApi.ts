import {
  apiDelete,
  apiGet,
  apiPost,
  type RequestOptions,
} from "./client";

import type {
  JournalAccuracyResponse,
  JournalDeleteResponse,
  JournalEntry,
  JournalEntryCreate,
  JournalEntryListResponse,
} from "./types/journal";

// The journal has no accounts behind it: it is shared by everyone using
// the backend, like the search history.

export function addJournalEntry(
  entry: JournalEntryCreate,
  options: RequestOptions = {}
): Promise<JournalEntry> {
  return apiPost<JournalEntry>(
    "/api/journal/entries",
    entry,
    {
      ...options,
      fallbackMessage: "Failed to save the journal entry.",
    }
  );
}

export function listJournalEntries(
  limit = 20,
  offset = 0,
  options: RequestOptions = {}
): Promise<JournalEntryListResponse> {
  return apiGet<JournalEntryListResponse>(
    "/api/journal/entries",
    {
      ...options,
      params: {
        limit,
        offset,
      },
      fallbackMessage: "Failed to fetch journal entries.",
    }
  );
}

export function getJournalAccuracy(
  options: RequestOptions = {}
): Promise<JournalAccuracyResponse> {
  return apiGet<JournalAccuracyResponse>(
    "/api/journal/accuracy",
    {
      ...options,
      fallbackMessage: "Failed to fetch the journal's accuracy.",
    }
  );
}

// Deletes one entry for everyone using the backend. It cannot be undone,
// so callers confirm with the user first.
export function deleteJournalEntry(
  entryId: number,
  options: RequestOptions = {}
): Promise<JournalDeleteResponse> {
  return apiDelete<JournalDeleteResponse>(
    `/api/journal/entries/${entryId}`,
    {
      ...options,
      fallbackMessage: "Failed to delete the journal entry.",
    }
  );
}
