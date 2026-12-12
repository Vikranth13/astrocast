import type {
  JournalAccuracyResponse,
  JournalComparisonAccuracy,
} from "../../api/types/journal";

import {
  LIMIT_LABELS,
  SOURCE_LABELS,
  describeMeanDifference,
  formatShare,
} from "./journalComparison";

import "./journal.css";

// Below this many compared entries, one more entry can move every figure
// a long way.
export const SMALL_SAMPLE = 10;

type AccuracySummaryProps = {
  accuracy: JournalAccuracyResponse;
};

function describeLimits(
  comparison: JournalComparisonAccuracy
): string | null {
  if (comparison.optimistic_limits.length === 0) {
    return null;
  }

  const named = comparison.optimistic_limits.map(
    (item) => `${LIMIT_LABELS[item.limit]} (${item.count})`
  ).join(", ");

  const subject = comparison.source === "forecast"
    ? "the forecast"
    : "the rescore";

  return `When ${subject} was too optimistic, observers named: ${named}.`;
}

// How AstroCast's forecasts, and its rescores of the same hours, compared
// with what observers saw.
function AccuracySummary({
  accuracy,
}: AccuracySummaryProps) {
  const largestSample = Math.max(
    0,
    ...accuracy.comparisons.map(
      (comparison) => comparison.compared
    )
  );

  const limitLines = accuracy.comparisons
    .map(describeLimits)
    .filter(
      (line): line is string => line !== null
    );

  return (
    <div className="ui-stack">
      <div className="journal-table-scroll">
        <table className="journal-table">
          <caption className="visually-hidden">
            AstroCast against observers, by comparison
          </caption>

          <thead>
            <tr>
              <th scope="col">Compared with</th>
              <th scope="col">Same rating</th>
              <th scope="col">Within one rating</th>
              <th scope="col">Average lean</th>
              <th scope="col">Average miss</th>
            </tr>
          </thead>

          <tbody>
            {accuracy.comparisons.map((comparison) => (
              <tr key={comparison.source}>
                <th scope="row">
                  {SOURCE_LABELS[comparison.source]}
                  <span className="journal-table-count">
                    {comparison.compared === 1
                      ? "1 entry"
                      : `${comparison.compared} entries`}
                  </span>
                </th>

                <td>
                  {formatShare(
                    comparison.same_rating,
                    comparison.compared
                  )}
                </td>

                <td>
                  {formatShare(
                    comparison.within_one_rating,
                    comparison.compared
                  )}
                </td>

                <td>
                  {describeMeanDifference(
                    comparison.mean_difference
                  )}
                </td>

                <td>
                  {comparison.mean_absolute_difference === null
                    ? "—"
                    : `${comparison.mean_absolute_difference} points`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="ui-caption">
        Averages use only the entries given a score, not a rating.
        The lean is the observer's score minus AstroCast's, averaged:
        too optimistic means AstroCast rated the sky better than people
        saw it.
      </p>

      {largestSample < SMALL_SAMPLE && (
        <p className="ui-caption">
          Fewer than {SMALL_SAMPLE} entries have been compared, so each new
          entry can move these figures a long way.
        </p>
      )}

      {limitLines.map((line) => (
        <p
          className="ui-caption"
          key={line}
        >
          {line}
        </p>
      ))}

      <p className="ui-footnote">
        Scoring rules {accuracy.scoring_version}. Entries saved under
        earlier rules are left out.
      </p>
    </div>
  );
}

export default AccuracySummary;
