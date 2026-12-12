import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
} from "react";

import {
  isCancelled,
  isRetryable,
} from "../../api/client";

import {
  addJournalEntry,
} from "../../api/journalApi";

import type {
  JournalEntry,
  JournalEntryCreate,
  LimitTag,
} from "../../api/types/journal";

import type {
  StargazingRating,
} from "../../api/types/observe";

import ErrorState from "../ui/ErrorState";

import {
  LIMIT_LABELS,
  LIMIT_TAGS,
  RATINGS,
  currentLocalDateTime,
  parseScore,
  ratingForScore,
} from "./journalComparison";

import "./journal.css";

type JournalEntryFormProps = {
  onSaved: (entry: JournalEntry) => void;
};

type RatingMode =
  | "score"
  | "rating";

// retryEntry is the entry to send again, or null when sending it again
// could not help, such as an unknown city or a rejected time.
type SaveError = {
  message: string;
  retryEntry: JournalEntryCreate | null;
};

// The values to send, or the message explaining what is missing. These
// checks only save a round trip; the backend checks everything again.
function buildEntry(
  city: string,
  observedAt: string,
  mode: RatingMode,
  scoreText: string,
  rating: StargazingRating | null,
  limits: LimitTag[]
): JournalEntryCreate | string {
  const trimmedCity = city.trim();

  if (!trimmedCity) {
    return "Please enter the city you observed from.";
  }

  if (!observedAt) {
    return "Please enter when you observed.";
  }

  const entry: JournalEntryCreate = {
    city: trimmedCity,
    observed_at: observedAt,
    limits,
  };

  if (mode === "score") {
    const score = parseScore(scoreText);

    if (score === null) {
      return "Enter a whole-number score from 0 to 100.";
    }

    return {
      ...entry,
      score,
    };
  }

  if (rating === null) {
    return "Choose a rating.";
  }

  return {
    ...entry,
    rating,
  };
}

// Records one observation. City and time are kept after a save, so
// several entries from one place are quick to add; the rating and limits
// start again empty.
function JournalEntryForm({
  onSaved,
}: JournalEntryFormProps) {
  const formId = useId();

  const [city, setCity] = useState("");

  const [observedAt, setObservedAt] = useState(
    () => currentLocalDateTime(new Date())
  );

  const [mode, setMode] =
    useState<RatingMode>("score");

  const [scoreText, setScoreText] = useState("");

  const [rating, setRating] =
    useState<StargazingRating | null>(null);

  const [limits, setLimits] =
    useState<LimitTag[]>([]);

  const [isSaving, setIsSaving] =
    useState(false);

  const [saveError, setSaveError] =
    useState<SaveError | null>(null);

  const saveRequest =
    useRef<AbortController | null>(null);

  // Leaving the page cancels a save still running.
  useEffect(() => {
    const request = saveRequest;

    return () => {
      request.current?.abort();
    };
  }, []);

  const typedScore = parseScore(scoreText);

  async function save(
    entry: JournalEntryCreate
  ) {
    const controller = new AbortController();

    saveRequest.current = controller;

    setIsSaving(true);
    setSaveError(null);

    try {
      const saved = await addJournalEntry(
        entry,
        {
          signal: controller.signal,
        }
      );

      setScoreText("");
      setRating(null);
      setLimits([]);

      onSaved(saved);
    } catch (error) {
      if (
        controller.signal.aborted
        || isCancelled(error)
      ) {
        return;
      }

      setSaveError({
        message:
          error instanceof Error
            ? error.message
            : "The entry could not be saved.",
        retryEntry: isRetryable(error)
          ? entry
          : null,
      });
    } finally {
      if (saveRequest.current === controller) {
        saveRequest.current = null;

        setIsSaving(false);
      }
    }
  }

  function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    // The button is disabled while saving, but Enter in a field would
    // still submit.
    if (isSaving) {
      return;
    }

    const entry = buildEntry(
      city,
      observedAt,
      mode,
      scoreText,
      rating,
      limits
    );

    if (typeof entry === "string") {
      setSaveError({
        message: entry,
        retryEntry: null,
      });
      return;
    }

    save(entry);
  }

  function toggleLimit(
    limit: LimitTag
  ) {
    setLimits(
      (current) => current.includes(limit)
        ? current.filter((item) => item !== limit)
        : [...current, limit]
    );
  }

  return (
    <form
      className="journal-form"
      aria-label="New journal entry"
      onSubmit={handleSubmit}
      noValidate
    >
      <div className="journal-field">
        <label htmlFor={`${formId}-city`}>
          City
        </label>

        <input
          id={`${formId}-city`}
          type="text"
          placeholder="Where you observed"
          value={city}
          maxLength={100}
          onChange={(event) =>
            setCity(event.target.value)
          }
        />
      </div>

      <div className="journal-field">
        <label htmlFor={`${formId}-time`}>
          When you observed
        </label>

        <input
          id={`${formId}-time`}
          type="datetime-local"
          value={observedAt}
          aria-describedby={`${formId}-time-help`}
          onChange={(event) =>
            setObservedAt(event.target.value)
          }
        />

        <span
          id={`${formId}-time-help`}
          className="ui-caption"
        >
          Local time where you observed. Entries can go back 30 days.
        </span>
      </div>

      <fieldset className="journal-fieldset">
        <legend>How the sky looked</legend>

        <div className="journal-choices">
          <label className="journal-choice">
            <input
              type="radio"
              name={`${formId}-mode`}
              checked={mode === "score"}
              onChange={() => setMode("score")}
            />
            A score from 0 to 100
          </label>

          <label className="journal-choice">
            <input
              type="radio"
              name={`${formId}-mode`}
              checked={mode === "rating"}
              onChange={() => setMode("rating")}
            />
            A rating
          </label>
        </div>

        {mode === "score" ? (
          <div className="journal-score">
            <label
              htmlFor={`${formId}-score`}
              className="visually-hidden"
            >
              Score from 0 to 100
            </label>

            <input
              id={`${formId}-score`}
              type="number"
              inputMode="numeric"
              min={0}
              max={100}
              step={1}
              value={scoreText}
              onChange={(event) =>
                setScoreText(event.target.value)
              }
            />

            <span
              className="journal-score-rating"
              aria-live="polite"
            >
              {typedScore === null
                ? "0 is clouded out, 100 is perfect"
                : `Rated ${ratingForScore(typedScore)}`}
            </span>
          </div>
        ) : (
          <div
            className="journal-choices"
            role="radiogroup"
            aria-label="Rating"
          >
            {RATINGS.map((choice) => (
              <label
                className="journal-choice"
                key={choice}
              >
                <input
                  type="radio"
                  name={`${formId}-rating`}
                  value={choice}
                  checked={rating === choice}
                  onChange={() => setRating(choice)}
                />
                {choice}
              </label>
            ))}
          </div>
        )}
      </fieldset>

      <fieldset className="journal-fieldset">
        <legend>What limited the view (optional)</legend>

        <div className="journal-choices">
          {LIMIT_TAGS.map((limit) => (
            <label
              className="journal-choice"
              key={limit}
            >
              <input
                type="checkbox"
                checked={limits.includes(limit)}
                onChange={() => toggleLimit(limit)}
              />
              {LIMIT_LABELS[limit]}
            </label>
          ))}
        </div>
      </fieldset>

      <button
        type="submit"
        className="journal-save"
        disabled={isSaving}
      >
        {isSaving
          ? "Saving..."
          : "Save entry"}
      </button>

      {saveError && (
        <ErrorState
          message={saveError.message}
          onRetry={
            saveError.retryEntry === null
              ? undefined
              : () => {
                if (saveError.retryEntry !== null) {
                  save(saveError.retryEntry);
                }
              }
          }
        />
      )}
    </form>
  );
}

export default JournalEntryForm;
