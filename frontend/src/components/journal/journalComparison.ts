import type {
  ComparisonSource,
  JournalEntry,
  LimitTag,
} from "../../api/types/journal";

import type {
  StargazingRating,
} from "../../api/types/observe";

// Best first, as the rating choices are listed.
export const RATINGS: StargazingRating[] = [
  "Excellent",
  "Good",
  "Okay",
  "Poor",
  "Bad",
];

// The same bands as get_rating in backend/services/scoring_service.py,
// so the rating shown beside a typed score is the one the backend will
// save.
const RATING_BANDS: {
  minimum: number;
  rating: StargazingRating;
}[] = [
  {
    minimum: 80,
    rating: "Excellent",
  },
  {
    minimum: 60,
    rating: "Good",
  },
  {
    minimum: 40,
    rating: "Okay",
  },
  {
    minimum: 20,
    rating: "Poor",
  },
];

export function ratingForScore(
  score: number
): StargazingRating {
  const band = RATING_BANDS.find(
    (candidate) => score >= candidate.minimum
  );

  return band ? band.rating : "Bad";
}

// A whole number from 0 to 100, or null for anything else, including an
// empty box and a decimal.
export function parseScore(
  text: string
): number | null {
  const trimmed = text.trim();

  if (!/^\d{1,3}$/.test(trimmed)) {
    return null;
  }

  const score = Number(trimmed);

  return score <= 100
    ? score
    : null;
}

// In the backend's order, which is also the order they are shown.
export const LIMIT_TAGS: LimitTag[] = [
  "clouds",
  "moon",
  "haze",
  "light_pollution",
  "wind",
  "dew_or_fog",
];

export const LIMIT_LABELS: Record<LimitTag, string> = {
  clouds: "Clouds",
  moon: "Moon",
  haze: "Haze",
  light_pollution: "Light pollution",
  wind: "Wind",
  dew_or_fog: "Dew or fog",
};

export const SOURCE_LABELS: Record<ComparisonSource, string> = {
  forecast: "Forecast made before you observed",
  rescored: "Rescored afterwards",
};

export function formatPlace(
  entry: JournalEntry
): string {
  return [
    entry.place.name,
    entry.place.region,
    entry.place.country,
  ].filter(Boolean).join(", ");
}

function plural(
  count: number,
  word: string
): string {
  return count === 1
    ? `${count} ${word}`
    : `${count} ${word}s`;
}

// steps is the observer's rating minus AstroCast's, so a negative number
// means AstroCast rated the sky better than it was.
export function describeRatingSteps(
  steps: number
): string {
  if (steps === 0) {
    return "Same rating";
  }

  const direction = steps < 0
    ? "too optimistic"
    : "too pessimistic";

  return `${plural(Math.abs(steps), "rating")} ${direction}`;
}

// difference is the observer's score minus AstroCast's.
export function describeScoreDifference(
  difference: number | null
): string | null {
  if (difference === null) {
    return null;
  }

  if (difference === 0) {
    return "same score";
  }

  return `${plural(Math.abs(difference), "point")} ${
    difference < 0
      ? "higher than you saw"
      : "lower than you saw"
  }`;
}

// The average of observer minus AstroCast, across entries with a score.
export function describeMeanDifference(
  mean: number | null
): string {
  if (mean === null) {
    return "—";
  }

  if (mean === 0) {
    return "No lean either way";
  }

  return `${Math.abs(mean)} points too ${
    mean < 0
      ? "optimistic"
      : "pessimistic"
  }`;
}

export function formatShare(
  part: number,
  whole: number
): string {
  if (whole === 0) {
    return "—";
  }

  return `${part} of ${whole} (${Math.round((part / whole) * 100)}%)`;
}

function pad(
  value: number
): string {
  return String(value).padStart(2, "0");
}

// The browser's current local time in the form a datetime-local input
// takes. It is only a starting point: the backend reads the time as local
// to the place observed.
export function currentLocalDateTime(
  now: Date
): string {
  return [
    `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`,
    `${pad(now.getHours())}:${pad(now.getMinutes())}`,
  ].join("T");
}
