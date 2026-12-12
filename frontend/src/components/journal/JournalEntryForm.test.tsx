import {
  fireEvent,
  render,
  screen,
} from "@testing-library/react";

import userEvent from "@testing-library/user-event";

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import JournalEntryForm from "./JournalEntryForm";

import {
  ApiRequestError,
} from "../../api/client";

import {
  addJournalEntry,
} from "../../api/journalApi";

import {
  makeEntry,
} from "../../test/journalFixtures";

import {
  WITH_SIGNAL,
} from "../../test/matchers";


vi.mock(
  "../../api/journalApi",
  () => ({
    addJournalEntry: vi.fn(),
  })
);


const mockedAddJournalEntry =
  vi.mocked(addJournalEntry);

beforeEach(() => {
  mockedAddJournalEntry.mockReset();
});


function renderForm() {
  const onSaved = vi.fn();

  render(
    <JournalEntryForm onSaved={onSaved} />
  );

  return onSaved;
}

function setTime(
  value: string
) {
  fireEvent.change(
    screen.getByLabelText("When you observed"),
    {
      target: {
        value,
      },
    }
  );
}

function saveButton() {
  return screen.getByRole(
    "button",
    {
      name: /Save entry|Saving/,
    }
  );
}


describe(
  "JournalEntryForm",
  () => {
    it(
      "starts at the current local time",
      () => {
        renderForm();

        const input = screen.getByLabelText(
          "When you observed"
        ) as HTMLInputElement;

        expect(input.value).toMatch(
          /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/
        );
      }
    );


    it(
      "sends a score with the city, time, and limits",
      async () => {
        const user = userEvent.setup();

        const saved = makeEntry();

        mockedAddJournalEntry.mockResolvedValue(saved);

        const onSaved = renderForm();

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "  Denver "
        );

        setTime("2026-12-11T21:18");

        await user.type(
          screen.getByRole("spinbutton", { name: "Score from 0 to 100" }),
          "70"
        );

        expect(
          screen.getByText("Rated Good")
        ).toBeInTheDocument();

        await user.click(
          screen.getByRole("checkbox", { name: "Moon" })
        );

        await user.click(
          screen.getByRole("checkbox", { name: "Haze" })
        );

        await user.click(saveButton());

        expect(mockedAddJournalEntry).toHaveBeenCalledWith(
          {
            city: "Denver",
            observed_at: "2026-12-11T21:18",
            score: 70,
            limits: ["moon", "haze"],
          },
          WITH_SIGNAL
        );

        expect(onSaved).toHaveBeenCalledWith(saved);

        // Ready for the next entry from the same place.
        expect(
          screen.getByRole("spinbutton", { name: "Score from 0 to 100" })
        ).toHaveValue(null);

        expect(
          screen.getByRole("checkbox", { name: "Moon" })
        ).not.toBeChecked();

        expect(
          screen.getByRole("textbox", { name: "City" })
        ).toHaveValue("  Denver ");
      }
    );


    it(
      "sends a rating instead when that is chosen",
      async () => {
        const user = userEvent.setup();

        mockedAddJournalEntry.mockResolvedValue(
          makeEntry()
        );

        renderForm();

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "Denver"
        );

        setTime("2026-12-11T21:18");

        await user.click(
          screen.getByRole("radio", { name: "A rating" })
        );

        expect(
          screen.queryByRole("spinbutton")
        ).not.toBeInTheDocument();

        await user.click(
          screen.getByRole("radio", { name: "Poor" })
        );

        await user.click(saveButton());

        expect(mockedAddJournalEntry).toHaveBeenCalledWith(
          {
            city: "Denver",
            observed_at: "2026-12-11T21:18",
            rating: "Poor",
            limits: [],
          },
          WITH_SIGNAL
        );
      }
    );


    it(
      "explains what is missing before sending anything",
      async () => {
        const user = userEvent.setup();

        renderForm();

        await user.click(saveButton());

        expect(
          screen.getByRole("alert")
        ).toHaveTextContent(
          "Please enter the city you observed from."
        );

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "Denver"
        );

        setTime("");

        await user.click(saveButton());

        expect(
          screen.getByRole("alert")
        ).toHaveTextContent(
          "Please enter when you observed."
        );

        setTime("2026-12-11T21:18");

        await user.type(
          screen.getByRole("spinbutton", { name: "Score from 0 to 100" }),
          "101"
        );

        await user.click(saveButton());

        expect(
          screen.getByRole("alert")
        ).toHaveTextContent(
          "Enter a whole-number score from 0 to 100."
        );

        await user.click(
          screen.getByRole("radio", { name: "A rating" })
        );

        await user.click(saveButton());

        expect(
          screen.getByRole("alert")
        ).toHaveTextContent("Choose a rating.");

        expect(mockedAddJournalEntry).not.toHaveBeenCalled();

        // Neither message offers a retry: the entry itself must change.
        expect(
          screen.queryByRole("button", { name: "Try again" })
        ).not.toBeInTheDocument();
      }
    );


    it(
      "disables Save while the entry is being saved",
      async () => {
        const user = userEvent.setup();

        mockedAddJournalEntry.mockReturnValue(
          new Promise(() => {})
        );

        renderForm();

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "Denver"
        );

        await user.type(
          screen.getByRole("spinbutton", { name: "Score from 0 to 100" }),
          "50"
        );

        await user.click(saveButton());

        expect(saveButton()).toBeDisabled();
        expect(saveButton()).toHaveTextContent("Saving...");

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "{Enter}"
        );

        expect(mockedAddJournalEntry).toHaveBeenCalledTimes(1);
      }
    );


    it(
      "shows a refused entry's message with no retry",
      async () => {
        const user = userEvent.setup();

        mockedAddJournalEntry.mockRejectedValue(
          new ApiRequestError({
            message: "No location found for city: Xyzzyqq",
            status: 404,
            code: "not_found",
          })
        );

        renderForm();

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "Xyzzyqq"
        );

        await user.type(
          screen.getByRole("spinbutton", { name: "Score from 0 to 100" }),
          "50"
        );

        await user.click(saveButton());

        expect(
          await screen.findByRole("alert")
        ).toHaveTextContent(
          "No location found for city: Xyzzyqq"
        );

        expect(
          screen.queryByRole("button", { name: "Try again" })
        ).not.toBeInTheDocument();

        expect(saveButton()).toBeEnabled();
      }
    );


    it(
      "sends the same entry again from Try again",
      async () => {
        const user = userEvent.setup();

        mockedAddJournalEntry
          .mockRejectedValueOnce(
            new ApiRequestError({
              message: "The weather forecast service could not be reached.",
              status: 502,
              code: "upstream_unavailable",
            })
          )
          .mockResolvedValueOnce(makeEntry());

        const onSaved = renderForm();

        await user.type(
          screen.getByRole("textbox", { name: "City" }),
          "Denver"
        );

        setTime("2026-12-11T21:18");

        await user.type(
          screen.getByRole("spinbutton", { name: "Score from 0 to 100" }),
          "70"
        );

        await user.click(saveButton());

        // The values stay, so nothing has to be typed again.
        expect(
          screen.getByRole("spinbutton", { name: "Score from 0 to 100" })
        ).toHaveValue(70);

        await user.click(
          await screen.findByRole("button", { name: "Try again" })
        );

        expect(mockedAddJournalEntry).toHaveBeenCalledTimes(2);

        expect(
          mockedAddJournalEntry.mock.calls[1][0]
        ).toEqual(
          mockedAddJournalEntry.mock.calls[0][0]
        );

        expect(onSaved).toHaveBeenCalledTimes(1);
      }
    );
  }
);
