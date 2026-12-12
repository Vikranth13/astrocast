import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  addJournalEntry,
  deleteJournalEntry,
  getJournalAccuracy,
  listJournalEntries,
} from "./journalApi";


const fetchMock = vi.fn<typeof fetch>();

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);

  fetchMock.mockImplementation(
    async () => new Response("{}")
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});


function requestedUrl(): URL {
  const [input] = fetchMock.mock.calls[0];

  return new URL(String(input));
}


describe(
  "journal API client",
  () => {
    it(
      "posts a new entry as JSON",
      async () => {
        const entry = {
          city: "Denver",
          observed_at: "2026-12-11T21:18",
          score: 70,
          limits: ["moon" as const],
        };

        await addJournalEntry(entry);

        const [input, init] = fetchMock.mock.calls[0];

        expect(
          new URL(String(input)).pathname
        ).toBe("/api/journal/entries");

        expect(init).toEqual({
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify(entry),
        });
      }
    );


    it(
      "passes a signal through with the body",
      async () => {
        const controller = new AbortController();

        await addJournalEntry(
          {
            city: "Denver",
            observed_at: "2026-12-11T21:18",
            rating: "Good",
            limits: [],
          },
          {
            signal: controller.signal,
          }
        );

        const [, init] = fetchMock.mock.calls[0];

        expect(init?.signal).toBe(controller.signal);
        expect(init?.method).toBe("POST");
      }
    );


    it(
      "reads the backend's message when an entry is refused",
      async () => {
        fetchMock.mockResolvedValueOnce(
          new Response(
            JSON.stringify({
              error: {
                code: "validation_error",
                message: "Entries can be at most 30 days old.",
                details: null,
              },
            }),
            {
              status: 422,
            }
          )
        );

        await expect(
          addJournalEntry({
            city: "Denver",
            observed_at: "2026-10-01T22:00",
            score: 50,
            limits: [],
          })
        ).rejects.toMatchObject({
          code: "validation_error",
          message: "Entries can be at most 30 days old.",
        });
      }
    );


    it(
      "asks for one page of entries",
      async () => {
        await listJournalEntries(20, 40);

        const url = requestedUrl();

        expect(url.pathname).toBe("/api/journal/entries");
        expect(url.searchParams.get("limit")).toBe("20");
        expect(url.searchParams.get("offset")).toBe("40");
      }
    );


    it(
      "asks for the accuracy summary",
      async () => {
        await getJournalAccuracy();

        expect(requestedUrl().pathname).toBe(
          "/api/journal/accuracy"
        );
      }
    );


    it(
      "deletes one entry by id",
      async () => {
        await deleteJournalEntry(12);

        const [input, init] = fetchMock.mock.calls[0];

        expect(
          new URL(String(input)).pathname
        ).toBe("/api/journal/entries/12");

        expect(init).toEqual({
          method: "DELETE",
        });
      }
    );
  }
);
