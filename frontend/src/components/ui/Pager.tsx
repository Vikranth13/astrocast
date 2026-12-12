import {
  Link,
} from "react-router";

import "./ui.css";

type PagerProps = {
  // Names the set being paged, such as "Alert pages".
  ariaLabel: string;
  page: number;
  pageCount: number;
  searchForPage: (page: number) => string;
};

// Previous and Next are links, not buttons, because each page has its own
// address. That keeps the page shareable and lets the browser's back
// button step through pages.
function Pager({
  ariaLabel,
  page,
  pageCount,
  searchForPage,
}: PagerProps) {
  return (
    <nav
      className="ui-pager"
      aria-label={ariaLabel}
    >
      {page > 1 ? (
        <Link
          className="ui-button-secondary ui-pager-link"
          to={{
            search: searchForPage(page - 1),
          }}
        >
          Previous
        </Link>
      ) : (
        <span
          className="ui-pager-placeholder"
          aria-hidden="true"
        />
      )}

      <span className="ui-caption">
        Page {page} of {pageCount}
      </span>

      {page < pageCount ? (
        <Link
          className="ui-button-secondary ui-pager-link"
          to={{
            search: searchForPage(page + 1),
          }}
        >
          Next
        </Link>
      ) : (
        <span
          className="ui-pager-placeholder"
          aria-hidden="true"
        />
      )}
    </nav>
  );
}

export default Pager;
