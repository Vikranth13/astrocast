import {
  describe,
  expect,
  it,
} from "vitest";

import {
  currentLocalDateTime,
  describeMeanDifference,
  describeRatingSteps,
  describeScoreDifference,
  formatPlace,
  formatShare,
  parseScore,
  ratingForScore,
} from "./journalComparison";

import {
  makeEntry,
} from "../../test/journalFixtures";


describe(
  "ratingForScore",
  () => {
    it.each([
      [100, "Excellent"],
      [80, "Excellent"],
      [79, "Good"],
      [60, "Good"],
      [59, "Okay"],
      [40, "Okay"],
      [39, "Poor"],
      [20, "Poor"],
      [19, "Bad"],
      [0, "Bad"],
    ])(
      "rates %i as %s, like the backend",
      (score, rating) => {
        expect(ratingForScore(score)).toBe(rating);
      }
    );
  }
);


describe(
  "parseScore",
  () => {
    it.each([
      ["0", 0],
      ["100", 100],
      [" 42 ", 42],
    ])(
      "reads %j as %i",
      (text, score) => {
        expect(parseScore(text)).toBe(score);
      }
    );


    it.each([
      "",
      "101",
      "-1",
      "4.5",
      "abc",
      "1000",
    ])(
      "refuses %j",
      (text) => {
        expect(parseScore(text)).toBeNull();
      }
    );
  }
);


describe(
  "comparison wording",
  () => {
    it.each([
      [0, "Same rating"],
      [-1, "1 rating too optimistic"],
      [-2, "2 ratings too optimistic"],
      [3, "3 ratings too pessimistic"],
    ])(
      "describes %i rating steps",
      (steps, text) => {
        expect(describeRatingSteps(steps)).toBe(text);
      }
    );


    it(
      "says AstroCast's score was higher when the difference is negative",
      () => {
        expect(describeScoreDifference(-30)).toBe(
          "30 points higher than you saw"
        );

        expect(describeScoreDifference(1)).toBe(
          "1 point lower than you saw"
        );

        expect(describeScoreDifference(0)).toBe(
          "same score"
        );

        expect(describeScoreDifference(null)).toBeNull();
      }
    );


    it(
      "describes the average lean",
      () => {
        expect(describeMeanDifference(-11.5)).toBe(
          "11.5 points too optimistic"
        );

        expect(describeMeanDifference(4)).toBe(
          "4 points too pessimistic"
        );

        expect(describeMeanDifference(0)).toBe(
          "No lean either way"
        );

        expect(describeMeanDifference(null)).toBe("—");
      }
    );


    it(
      "gives a share as a count and a percentage",
      () => {
        expect(formatShare(4, 9)).toBe("4 of 9 (44%)");
        expect(formatShare(0, 0)).toBe("—");
      }
    );


    it(
      "names the place with whatever parts it has",
      () => {
        expect(formatPlace(makeEntry())).toBe(
          "Denver, Colorado, United States"
        );

        expect(
          formatPlace(
            makeEntry({
              place: {
                ...makeEntry().place,
                region: null,
              },
            })
          )
        ).toBe("Denver, United States");
      }
    );
  }
);


describe(
  "currentLocalDateTime",
  () => {
    it(
      "formats the browser's local time for a datetime-local input",
      () => {
        expect(
          currentLocalDateTime(
            new Date(2026, 0, 5, 7, 3)
          )
        ).toBe("2026-01-05T07:03");
      }
    );
  }
);
