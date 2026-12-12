import type {
  JournalEntry,
} from "../../api/types/journal";

import JournalEntryCard from "./JournalEntryCard";

import "./journal.css";

type JournalEntryListProps = {
  entries: JournalEntry[];
  onDelete: (entry: JournalEntry) => Promise<void>;
};

function JournalEntryList({
  entries,
  onDelete,
}: JournalEntryListProps) {
  return (
    <ul
      className="journal-entries"
      aria-label="Journal entries"
    >
      {entries.map((entry) => (
        <li key={entry.id}>
          <JournalEntryCard
            entry={entry}
            onDelete={onDelete}
          />
        </li>
      ))}
    </ul>
  );
}

export default JournalEntryList;
