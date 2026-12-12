// Mirrors backend/schemas/journal.py. observed_local_time and
// observed_hour are local to the place with no offset, like forecast
// times. observed_at, retrieved_at, and created_at are UTC.

import type {
  ForecastConditions,
  ForecastLocation,
  StargazingRating,
} from "./observe";

export type LimitTag =
  | "clouds"
  | "moon"
  | "haze"
  | "light_pollution"
  | "wind"
  | "dew_or_fog";

export type ComparisonSource =
  | "forecast"
  | "rescored";

// POST /api/journal/entries. Give either score or rating, not both.
export type JournalEntryCreate = {
  city: string;
  observed_at: string;
  score?: number;
  rating?: StargazingRating;
  limits: LimitTag[];
};

// What AstroCast said about the observed hour. rating_steps is the
// observer's rating minus AstroCast's, in bands, so a negative number
// means AstroCast was too optimistic. score_difference is null when the
// observer gave a rating instead of a number.
export type JournalComparison = {
  score: number;
  rating: StargazingRating;
  retrieved_at: string;
  conditions: ForecastConditions | null;
  rating_steps: number;
  score_difference: number | null;
};

export type JournalEntry = {
  id: number;
  place: ForecastLocation;
  observed_at: string;
  observed_local_time: string;
  observed_hour: string;
  score: number | null;
  rating: StargazingRating;
  limits: LimitTag[];
  forecast: JournalComparison | null;
  rescored: JournalComparison | null;
  scoring_version: string;
  created_at: string;
};

// GET /api/journal/entries
export type JournalEntryListResponse = {
  total: number;
  count: number;
  entries: JournalEntry[];
};

export type LimitCount = {
  limit: LimitTag;
  count: number;
};

// within_one_rating includes exact matches. The averages cover only the
// entries with a score, and are null when there are none.
export type JournalComparisonAccuracy = {
  source: ComparisonSource;
  compared: number;
  same_rating: number;
  within_one_rating: number;
  too_optimistic: number;
  too_pessimistic: number;
  scored: number;
  mean_difference: number | null;
  mean_absolute_difference: number | null;
  optimistic_limits: LimitCount[];
};

// GET /api/journal/accuracy
export type JournalAccuracyResponse = {
  scoring_version: string;
  entries: number;
  comparisons: JournalComparisonAccuracy[];
};

// DELETE /api/journal/entries/{id}
export type JournalDeleteResponse = {
  deleted_id: number;
};
