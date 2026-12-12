import {
  render,
  screen,
  within,
} from "@testing-library/react";

import userEvent from "@testing-library/user-event";

import {
  MemoryRouter,
} from "react-router";

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import Journal from "./Journal";

import {
  ApiRequestError,
} from "../api/client";

import {
  addJournalEntry,
  deleteJournalEntry,
  getJournalAccuracy,
  listJournalEntries,
} from "../api/journalApi";

import {
  ACCURACY,
  EMPTY_ACCURACY,
  makeEntry,
  makeEntryList,
} from "../test/journalFixtures";

import {
  WITH_SIGNAL,
} from "../test/matchers";


vi.mock(
  "../api/journalApi",
  () => ({
    addJournalEntry: vi.fn(),
    deleteJournalEntry: vi.fn(),
    getJournalAccuracy: vi.fn(),
    listJournalEntries: vi.fn(),
  })
);


const mockedAddJournalEntry =
  vi.mocked(addJournalEntry);

const mockedDeleteJournalEntry =
  vi.mocked(deleteJournalEntry);

const mockedGetJournalAccuracy =
  vi.mocked(getJournalAccuracy);

const mockedListJournalEntries =
  vi.mocked(listJournalEntries);


const DENVER_ENTRY_NAME =
  "Denver, Colorado, United States, 2026-12-11 21:18 local time, you saw 70 Good";

beforeEach(() => {
  vi.resetAllMocks();

  mockedListJournalEntries.mockResolvedValue(
    makeEntryList([makeEntry()])
  );

  mockedGetJournalAccuracy.mockResolvedValue(
    ACCURACY
  );
});


function renderAt(
  path = "/journal"
) {
  return render(
    <MemoryRouter
      initialEntries={[path]}
    >
      <Journal />
    </MemoryRouter>
  );
}

function entryList() {
  return screen.findByRole(
    "list",
    {
      name: "Journal entries",
    }
  );
}


describe(
  "Journal page",
  () => {
    it(
      "says so when the journal is empty",
      async () => {
        mockedListJournalEntries.mockResolvedValue(
          makeEntryList([])
        );

        mockedGetJournalAccuracy.mockResolvedValue(
          EMPTY_ACCURACY
        );

        renderAt();

        expect(
          await screen.findByText(
            "No entries yet. Record your first night above."
          )
        ).toBeInTheDocument();

        expect(
          screen.getByText(
            "Nothing to compare yet. Each entry you add is counted here."
          )
        ).toBeInTheDocument();
      }
    );


    it(
      "shows each entry beside both of AstroCast's numbers",
      async () => {
        renderAt();

        const entry = within(
          await entryList()
        ).getByRole(
          "article",
          {
            name: DENVER_ENTRY_NAME,
          }
        );

        expect(entry).toHaveTextContent("You saw: 70 Good");

        expect(entry).toHaveTextContent(
          "1 rating too optimistic, 30 points higher than you saw"
        );

        expect(
          within(entry).getByRole(
            "list",
            {
              name: "What limited the view",
            }
          )
        ).toHaveTextContent("MoonHaze");

        expect(mockedListJournalEntries).toHaveBeenCalledWith(
          20,
          0,
          WITH_SIGNAL
        );
      }
    );


    it(
      "explains an entry with no earlier forecast",
      async () => {
        mockedListJournalEntries.mockResolvedValue(
          makeEntryList([
            makeEntry({
              forecast: null,
            }),
          ])
        );

        renderAt();

        expect(
          within(await entryList()).getByText(
            /No forecast saved before you observed covered this hour/
          )
        ).toBeInTheDocument();
      }
    );


    it(
      "summarizes accuracy and warns while the sample is small",
      async () => {
        renderAt();

        const table = await screen.findByRole("table");

        const forecastRow = within(table).getByRole(
          "row",
          {
            name: /Forecast made before you observed/,
          }
        );

        expect(forecastRow).toHaveTextContent("0 of 1 (0%)");
        expect(forecastRow).toHaveTextContent("30 points too optimistic");

        const rescoredRow = within(table).getByRole(
          "row",
          {
            name: /Rescored afterwards/,
          }
        );

        expect(rescoredRow).toHaveTextContent("3 entries");
        expect(rescoredRow).toHaveTextContent("1 of 3 (33%)");
        expect(rescoredRow).toHaveTextContent("18.5 points");

        expect(
          screen.getByText(/Fewer than 10 entries have been compared/)
        ).toBeInTheDocument();

        expect(
          screen.getByText(
            "When the forecast was too optimistic, observers named: Moon (1), Haze (1)."
          )
        ).toBeInTheDocument();
      }
    );


    it(
      "shows a new entry and reloads the list and the summary",
      async () => {
        const user = userEvent.setup();

        const saved = makeEntry({
          id: 2,
          observed_local_time: "2026-12-10T22:10",
          observed_hour: "2026-12-10T22:00",
          score: null,
          rating: "Good",
          forecast: null,
        });

        mockedAddJournalEntry.mockResolvedValue(saved);

        renderAt();

        await entryList();

        expect(mockedListJournalEntries).toHaveBeenCalledTimes(1);
        expect(mockedGetJournalAccuracy).toHaveBeenCalledTimes(1);

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "Denver"
        );

        await user.click(
          screen.getByRole("radio", { name: "A rating" })
        );

        await user.click(
          screen.getByRole("radio", { name: "Good" })
        );

        await user.click(
          screen.getByRole("button", { name: "Save entry" })
        );

        expect(
          await screen.findByText(
            "Saved. Here is how AstroCast compared:"
          )
        ).toBeInTheDocument();

        expect(
          screen.getByRole(
            "article",
            {
              name: "Denver, Colorado, United States, 2026-12-10 22:10 local time, you saw Good",
            }
          )
        ).toHaveTextContent("You saw: Good");

        expect(mockedListJournalEntries).toHaveBeenCalledTimes(2);
        expect(mockedGetJournalAccuracy).toHaveBeenCalledTimes(2);
      }
    );


    it(
      "asks before deleting an entry, then reloads",
      async () => {
        const user = userEvent.setup();

        mockedDeleteJournalEntry.mockResolvedValue({
          deleted_id: 1,
        });

        renderAt();

        await user.click(
          within(await entryList()).getByRole(
            "button",
            {
              name: `Delete the entry for ${DENVER_ENTRY_NAME}`,
            }
          )
        );

        const confirm = screen.getByRole(
          "group",
          {
            name: "Confirm deleting the entry for Denver, Colorado, United States",
          }
        );

        expect(
          within(confirm).getByRole("button", { name: "Cancel" })
        ).toHaveFocus();

        expect(mockedDeleteJournalEntry).not.toHaveBeenCalled();

        mockedListJournalEntries.mockResolvedValue(
          makeEntryList([])
        );

        await user.click(
          within(confirm).getByRole("button", { name: "Yes, delete it" })
        );

        expect(mockedDeleteJournalEntry).toHaveBeenCalledWith(1);

        expect(
          await screen.findByText(
            "No entries yet. Record your first night above."
          )
        ).toBeInTheDocument();

        expect(mockedGetJournalAccuracy).toHaveBeenCalledTimes(2);
      }
    );


    it(
      "keeps the question open when a delete fails",
      async () => {
        const user = userEvent.setup();

        mockedDeleteJournalEntry.mockRejectedValue(
          new ApiRequestError({
            message: "The observation journal is unavailable because the database could not be reached.",
            status: 503,
            code: "service_unavailable",
          })
        );

        renderAt();

        await user.click(
          within(await entryList()).getByRole(
            "button",
            {
              name: `Delete the entry for ${DENVER_ENTRY_NAME}`,
            }
          )
        );

        await user.click(
          screen.getByRole("button", { name: "Yes, delete it" })
        );

        expect(
          await screen.findByText(
            /The observation journal is unavailable/
          )
        ).toBeInTheDocument();

        expect(
          screen.getByRole("button", { name: "Yes, delete it" })
        ).toBeEnabled();
      }
    );


    it(
      "offers Try again when the list cannot load",
      async () => {
        const user = userEvent.setup();

        mockedListJournalEntries.mockRejectedValueOnce(
          new ApiRequestError({
            message: "The observation journal is unavailable because the database could not be reached.",
            status: 503,
            code: "service_unavailable",
          })
        );

        renderAt();

        await user.click(
          await screen.findByRole("button", { name: "Try again" })
        );

        expect(
          await entryList()
        ).toBeInTheDocument();
      }
    );


    it(
      "pages through entries with the shared pager",
      async () => {
        mockedListJournalEntries.mockResolvedValue(
          makeEntryList(
            [makeEntry()],
            45
          )
        );

        renderAt("/journal?page=3");

        await entryList();

        expect(mockedListJournalEntries).toHaveBeenCalledWith(
          20,
          40,
          WITH_SIGNAL
        );

        expect(
          screen.getByText("Showing 41–41 of 45 entries")
        ).toBeInTheDocument();

        const pager = screen.getByRole(
          "navigation",
          {
            name: "Journal pages",
          }
        );

        expect(pager).toHaveTextContent("Page 3 of 3");

        expect(
          within(pager).getByRole("link", { name: "Previous" })
        ).toHaveAttribute(
          "href",
          "/journal?page=2"
        );
      }
    );
  }
);
