import ConfirmAction from "../ui/ConfirmAction";

type ClearHistoryControlProps = {
  onConfirm: () => Promise<void>;
};

// Clearing deletes the shared history for good, so the button only asks
// first.
function ClearHistoryControl({
  onConfirm,
}: ClearHistoryControlProps) {
  return (
    <ConfirmAction
      triggerLabel="Clear history"
      groupLabel="Confirm clearing the search history"
      prompt={
        "Clear every recent search and earlier check? This cannot "
        + "be undone, and it clears the history for everyone using this "
        + "AstroCast server."
      }
      confirmLabel="Yes, clear history"
      busyLabel="Clearing..."
      fallbackErrorMessage="The history could not be cleared."
      onConfirm={onConfirm}
    />
  );
}

export default ClearHistoryControl;
