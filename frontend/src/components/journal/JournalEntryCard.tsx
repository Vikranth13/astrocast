import type {
  JournalComparison,
  JournalEntry,
} from "../../api/types/journal";

import ConfirmAction from "../ui/ConfirmAction";

import {
  formatLocalTime,
  formatUtc,
} from "../../utils/format";

import {
  LIMIT_LABELS,
  SOURCE_LABELS,
  describeRatingSteps,
  describeScoreDifference,
  formatPlace,
} from "./journalComparison";

import "./journal.css";

type JournalEntryCardProps = {
  entry: JournalEntry;
  // Offered in the list. The card shown right after saving has none.
  onDelete?: (entry: JournalEntry) => Promise<void>;
};

type ComparisonLineProps = {
  comparison: JournalComparison | null;
  missingMessage: string;
  showRetrievedAt: boolean;
};

function ComparisonLine({
  comparison,
  missingMessage,
  showRetrievedAt,
}: ComparisonLineProps) {
  if (comparison === null) {
    return (
      <span className="ui-muted">
        {missingMessage}
      </span>
    );
  }

  const difference = describeScoreDifference(
    comparison.score_difference
  );

  return (
    <span>
      <strong className="journal-astrocast-score">
        {comparison.score} {comparison.rating}
      </strong>
      {" · "}
      {describeRatingSteps(comparison.rating_steps)}
      {difference ? `, ${difference}` : ""}
      {showRetrievedAt && (
        <span className="ui-caption">
          {" "}(checked{" "}
          <span className="journal-time">
            {formatUtc(comparison.retrieved_at)}
          </span>)
        </span>
      )}
    </span>
  );
}

// One observation beside AstroCast's two numbers for its hour.
function JournalEntryCard({
  entry,
  onDelete,
}: JournalEntryCardProps) {
  const place = formatPlace(entry);

  const observed = formatLocalTime(
    entry.observed_local_time
  );

  const seen = entry.score === null
    ? entry.rating
    : `${entry.score} ${entry.rating}`;

  // What was seen is part of the name, so two entries from one place
  // and minute still have different names, and so do their Delete
  // buttons.
  const name = `${place}, ${observed}, you saw ${seen}`;

  return (
    <article
      className="journal-entry"
      aria-label={name}
    >
      <div className="journal-entry-header">
        <span className="journal-entry-place">
          {place}
        </span>

        <span className="ui-caption">
          <span className="journal-time">{observed}</span>
          , compared at{" "}
          <span className="journal-time">
            {formatLocalTime(entry.observed_hour)}
          </span>
        </span>
      </div>

      <p className="journal-entry-observed">
        You saw:{" "}
        <strong>{seen}</strong>
      </p>

      <dl className="journal-comparisons">
        <div>
          <dt className="ui-label">
            {SOURCE_LABELS.forecast}
          </dt>

          <dd>
            <ComparisonLine
              comparison={entry.forecast}
              missingMessage="No forecast saved before you observed covered this hour. Search the city on Observe Tonight before you go out to have one to compare."
              showRetrievedAt
            />
          </dd>
        </div>

        <div>
          <dt className="ui-label">
            {SOURCE_LABELS.rescored}
          </dt>

          <dd>
            <ComparisonLine
              comparison={entry.rescored}
              missingMessage="The weather data did not include this hour."
              showRetrievedAt={false}
            />
          </dd>
        </div>
      </dl>

      {entry.limits.length > 0 && (
        <ul
          className="ui-badge-row journal-limits"
          aria-label="What limited the view"
        >
          {entry.limits.map((limit) => (
            <li
              className="ui-badge"
              key={limit}
            >
              {LIMIT_LABELS[limit]}
            </li>
          ))}
        </ul>
      )}

      {onDelete && (
        <ConfirmAction
          triggerLabel="Delete"
          triggerAriaLabel={`Delete the entry for ${name}`}
          groupLabel={`Confirm deleting the entry for ${place}`}
          prompt="Delete this entry? This cannot be undone, and it deletes it for everyone using this AstroCast server."
          confirmLabel="Yes, delete it"
          busyLabel="Deleting..."
          fallbackErrorMessage="The entry could not be deleted."
          onConfirm={() => onDelete(entry)}
        />
      )}
    </article>
  );
}

export default JournalEntryCard;
