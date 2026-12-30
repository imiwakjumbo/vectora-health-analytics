import { useEffect } from 'react';

const BASE = 'VECTORA';

/** Keep document.title in step with the page (WCAG 2.4.2 Page Titled). */
export function useDocumentTitle(title?: string) {
  useEffect(() => {
    document.title = title
      ? `${title} · ${BASE}`
      : `${BASE} - Engineering Intelligence from Health Data`;
  }, [title]);
}

export function useRouteAnnouncement(message: string) {
  useEffect(() => {
    // WCAG 3.2.2: on client-side navigation, assistive tech users get an audible cue
    window.setTimeout(() => {
      const node = document.querySelector('[data-route-announcer]');
      if (node) node.textContent = message;
    }, 50);
  }, [message]);
}
