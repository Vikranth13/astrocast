import type {
  JournalAccuracyResponse,
  JournalComparison,
  JournalEntry,
  JournalEntryListResponse,
} from "../api/types/journal";

export const CLEAR_CONDITIONS = {
  cloud_cover_percent: 0,
  precipitation_probability_percent: 1,
  temperature_f: 41.9,
  wind_speed_mph: 6.2,
  visibility_miles: 40.64,
};

export function makeComparison(
  overrides: Partial<JournalComparison> = {}
): JournalComparison {
  return {
    score: 100,
    rating: "Excellent",
    retrieved_at: "2026-12-12T04:15:41Z",
    conditions: CLEAR_CONDITIONS,
    rating_steps: -1,
    score_difference: -30,
    ...overrides,
  };
}

export function makeEntry(
  overrides: Partial<JournalEntry> = {}
): JournalEntry {
  return {
    id: 1,
    place: {
      name: "Denver",
      region: "Colorado",
      country: "United States",
      latitude: 39.73915,
      longitude: -104.9847,
      timezone: "America/Denver",
    },
    observed_at: "2026-12-12T04:18:00Z",
    observed_local_time: "2026-12-11T21:18",
    observed_hour: "2026-12-11T21:00",
    score: 70,
    rating: "Good",
    limits: ["moon", "haze"],
    forecast: makeComparison(),
    rescored: makeComparison({
      retrieved_at: "2026-12-12T04:15:42Z",
    }),
    scoring_version: "weather-1",
    created_at: "2026-12-12T04:15:42Z",
    ...overrides,
  };
}

export function makeEntryList(
  entries: JournalEntry[],
  total = entries.length
): JournalEntryListResponse {
  return {
    total,
    count: entries.length,
    entries,
  };
}

export const EMPTY_ACCURACY: JournalAccuracyResponse = {
  scoring_version: "weather-1",
  entries: 0,
  comparisons: [
    {
      source: "forecast",
      compared: 0,
      same_rating: 0,
      within_one_rating: 0,
      too_optimistic: 0,
      too_pessimistic: 0,
      scored: 0,
      mean_difference: null,
      mean_absolute_difference: null,
      optimistic_limits: [],
    },
    {
      source: "rescored",
      compared: 0,
      same_rating: 0,
      within_one_rating: 0,
      too_optimistic: 0,
      too_pessimistic: 0,
      scored: 0,
      mean_difference: null,
      mean_absolute_difference: null,
      optimistic_limits: [],
    },
  ],
};

export const ACCURACY: JournalAccuracyResponse = {
  scoring_version: "weather-1",
  entries: 3,
  comparisons: [
    {
      source: "forecast",
      compared: 1,
      same_rating: 0,
      within_one_rating: 1,
      too_optimistic: 1,
      too_pessimistic: 0,
      scored: 1,
      mean_difference: -30,
      mean_absolute_difference: 30,
      optimistic_limits: [
        {
          limit: "moon",
          count: 1,
        },
        {
          limit: "haze",
          count: 1,
        },
      ],
    },
    {
      source: "rescored",
      compared: 3,
      same_rating: 1,
      within_one_rating: 3,
      too_optimistic: 2,
      too_pessimistic: 0,
      scored: 2,
      mean_difference: -11.5,
      mean_absolute_difference: 18.5,
      optimistic_limits: [
        {
          limit: "clouds",
          count: 1,
        },
      ],
    },
  ],
};
