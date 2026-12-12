import {
  useState,
  type ReactNode,
} from "react";

import ErrorState from "./ErrorState";

import "./ui.css";

type ConfirmActionProps = {
  triggerLabel: string;
  // Names the target when the visible label alone does not, such as one
  // Delete button among many.
  triggerAriaLabel?: string;
  groupLabel: string;
  prompt: ReactNode;
  confirmLabel: string;
  busyLabel: string;
  fallbackErrorMessage: string;
  onConfirm: () => Promise<void>;
};

// A button for something that cannot be undone. It only asks first, and
// focus moves to Cancel, so pressing Enter by habit backs out instead of
// going ahead. A failure keeps the question open and shows why.
function ConfirmAction({
  triggerLabel,
  triggerAriaLabel,
  groupLabel,
  prompt,
  confirmLabel,
  busyLabel,
  fallbackErrorMessage,
  onConfirm,
}: ConfirmActionProps) {
  const [isConfirming, setIsConfirming] =
    useState(false);

  const [isWorking, setIsWorking] =
    useState(false);

  const [errorMessage, setErrorMessage] =
    useState("");

  async function handleConfirm() {
    setIsWorking(true);
    setErrorMessage("");

    try {
      await onConfirm();

      setIsConfirming(false);
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : fallbackErrorMessage
      );
    } finally {
      setIsWorking(false);
    }
  }

  if (!isConfirming) {
    return (
      <button
        type="button"
        className="ui-button-secondary ui-confirm-trigger"
        aria-label={triggerAriaLabel}
        onClick={() => setIsConfirming(true)}
      >
        {triggerLabel}
      </button>
    );
  }

  return (
    <div
      className="ui-confirm"
      role="group"
      aria-label={groupLabel}
    >
      <p>{prompt}</p>

      <div className="ui-confirm-actions">
        <button
          type="button"
          onClick={handleConfirm}
          disabled={isWorking}
        >
          {isWorking
            ? busyLabel
            : confirmLabel}
        </button>

        <button
          type="button"
          className="ui-button-secondary"
          onClick={() => {
            setIsConfirming(false);
            setErrorMessage("");
          }}
          disabled={isWorking}
          autoFocus
        >
          Cancel
        </button>
      </div>

      {errorMessage && (
        <ErrorState message={errorMessage} />
      )}
    </div>
  );
}

export default ConfirmAction;
