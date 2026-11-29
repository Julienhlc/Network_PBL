import { useEffect } from "react";
import { CloseIcon } from "./icons";

/** Modal shell: backdrop click and Escape close it. */
function Dialog({ title, onClose, children, footer = null, onSubmit = null, wide = false }) {
  useEffect(() => {
    function handleKey(event) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [onClose]);

  const Shell = onSubmit ? "form" : "div";
  return (
    <div
      className="dialog-backdrop"
      onMouseDown={(event) => event.target === event.currentTarget && onClose()}
    >
      <Shell
        className={`dialog ${wide ? "dialog-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onSubmit={
          onSubmit
            ? (event) => {
                event.preventDefault();
                onSubmit();
              }
            : undefined
        }
      >
        <header className="dialog-header">
          <h2>{title}</h2>
          <button className="icon-button" type="button" aria-label="Close" onClick={onClose}>
            <CloseIcon />
          </button>
        </header>
        <div className="dialog-body">{children}</div>
        {footer && <footer className="dialog-footer">{footer}</footer>}
      </Shell>
    </div>
  );
}

export default Dialog;
