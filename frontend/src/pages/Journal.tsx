import {
  useMemo,
  useState,
} from "react";

import {
  Link,
  useSearchParams,
} from "react-router";

import {
  deleteJournalEntry,
  getJournalAccuracy,
  listJournalEntries,
} from "../api/journalApi";

import type {
  JournalEntry,
  JournalEntryListResponse,
} from "../api/types/journal";

import SourceState from "../components/SourceState";

import AccuracySummary from "../components/journal/AccuracySummary";
import JournalEntryCard from "../components/journal/JournalEntryCard";
import JournalEntryForm from "../components/journal/JournalEntryForm";
import JournalEntryList from "../components/journal/JournalEntryList";

import EmptyState from "../components/ui/EmptyState";
import PageSection from "../components/ui/PageSection";
import Pager from "../components/ui/Pager";

import {
  forgetCachedResource,
  useApiResource,
} from "../hooks/useApiResource";

import "../components/journal/journal.css";

export const JOURNAL_PAGE_SIZE = 20;

const JOURNAL_PAGE_PARAM = "page";

const ACCURACY_CACHE_KEY = "journal:accuracy";

function entriesCacheKey(
  page: number
): string {
  return `journal:entries:${page}`;
}

function readJournalPage(
  params: URLSearchParams
): number {
  const raw = params.get(JOURNAL_PAGE_PARAM);

  if (raw === null || !/^\d+$/.test(raw)) {
    return 1;
  }

  return Math.max(1, Number(raw));
}

function searchForPage(
  page: number
): string {
  return page <= 1
    ? ""
    : `?${JOURNAL_PAGE_PARAM}=${page}`;
}

type EntryResultsProps = {
  data: JournalEntryListResponse;
  page: number;
  onDelete: (entry: JournalEntry) => Promise<void>;
};

function EntryResults({
  data,
  page,
  onDelete,
}: EntryResultsProps) {
  if (data.total === 0) {
    return (
      <EmptyState
        message="No entries yet. Record your first night above."
      />
    );
  }

  const pageCount = Math.ceil(
    data.total / JOURNAL_PAGE_SIZE
  );

  // An old link, or deleting the last entry on the last page, can point
  // past the end.
  if (data.entries.length === 0) {
    return (
      <div className="ui-stack">
        <EmptyState
          message={`Page ${page} is past the last page of entries.`}
        />

        <Link
          className="back-link"
          to={{
            search: searchForPage(pageCount),
          }}
        >
          Go to page {pageCount}
        </Link>
      </div>
    );
  }

  const first = (page - 1) * JOURNAL_PAGE_SIZE + 1;
  const last = first + data.count - 1;

  return (
    <div className="ui-stack">
      <p
        className="ui-caption"
        aria-live="polite"
      >
        Showing {first}–{last} of {data.total}{" "}
        {data.total === 1 ? "entry" : "entries"}
      </p>

      <JournalEntryList
        entries={data.entries}
        onDelete={onDelete}
      />

      {pageCount > 1 && (
        <Pager
          ariaLabel="Journal pages"
          page={page}
          pageCount={pageCount}
          searchForPage={searchForPage}
        />
      )}
    </div>
  );
}

function Journal() {
  const [searchParams] = useSearchParams();

  const page = readJournalPage(
    searchParams
  );

  // Raised after every save and delete. Each new value gives the loaders
  // below a new identity, so the list and the accuracy load again.
  const [changeCount, setChangeCount] =
    useState(0);

  const [lastSaved, setLastSaved] =
    useState<JournalEntry | null>(null);

  const loadEntries = useMemo(
    () => {
      const offset = (page - 1) * JOURNAL_PAGE_SIZE;

      return (options: { signal: AbortSignal }) => {
        void changeCount;

        return listJournalEntries(
          JOURNAL_PAGE_SIZE,
          offset,
          options
        );
      };
    },
    [page, changeCount]
  );

  const loadAccuracy = useMemo(
    () => (options: { signal: AbortSignal }) => {
      void changeCount;

      return getJournalAccuracy(options);
    },
    [changeCount]
  );

  const entries = useApiResource(
    loadEntries,
    entriesCacheKey(page)
  );

  const accuracy = useApiResource(
    loadAccuracy,
    ACCURACY_CACHE_KEY
  );

  function handleSaved(
    entry: JournalEntry
  ) {
    setLastSaved(entry);

    setChangeCount((count) => count + 1);
  }

  // A failure is left to propagate, so the confirmation stays open and
  // shows the error.
  async function handleDelete(
    entry: JournalEntry
  ) {
    await deleteJournalEntry(entry.id);

    // The cached page still lists the entry just deleted.
    forgetCachedResource(
      entriesCacheKey(page)
    );

    if (lastSaved?.id === entry.id) {
      setLastSaved(null);
    }

    setChangeCount((count) => count + 1);
  }

  return (
    <section className="page journal-page">
      <h1>Observation Journal</h1>

      <p className="page-intro">
        Record how the sky actually looked. AstroCast compares it with
        what it said for the same place and hour, to measure its own
        accuracy.
      </p>

      <div className="page-sections">
        <PageSection
          title="New entry"
          description="Search the city on Observe Tonight before you go out, so there is a forecast to compare with. AstroCast also rescores the hour from the latest weather data when you save."
        >
          <JournalEntryForm
            onSaved={handleSaved}
          />

          {lastSaved && (
            <div
              className="ui-stack"
              aria-live="polite"
            >
              <p className="ui-caption">
                Saved. Here is how AstroCast compared:
              </p>

              <JournalEntryCard
                entry={lastSaved}
              />
            </div>
          )}
        </PageSection>

        <PageSection
          title="How accurate is AstroCast?"
          description="Observers' ratings against AstroCast's numbers for the same hours, under the current scoring rules."
        >
          <SourceState
            resource={accuracy}
            loadingMessage="Loading the accuracy summary..."
          >
            {(data) => (
              data.entries === 0 ? (
                <EmptyState
                  message="Nothing to compare yet. Each entry you add is counted here."
                />
              ) : (
                <AccuracySummary
                  accuracy={data}
                />
              )
            )}
          </SourceState>
        </PageSection>

        <PageSection
          title="Entries"
          description="Latest observation first. The journal is shared by everyone using this AstroCast server."
        >
          <SourceState
            resource={entries}
            loadingMessage="Loading journal entries..."
          >
            {(data) => (
              <EntryResults
                data={data}
                page={page}
                onDelete={handleDelete}
              />
            )}
          </SourceState>
        </PageSection>
      </div>
    </section>
  );
}

export default Journal;
