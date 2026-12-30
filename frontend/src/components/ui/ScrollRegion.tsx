import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';

/**
 * Scrollable region with keyboard access.
 *
 * A table (or other block) that only overflows on narrow screens would otherwise be impossible to
 * scroll with a keyboard once it has no focusable content (WCAG 2.1.1; axe
 * "scrollable-region-focusable"). The box becomes a named, focusable region only while its
 * content actually overflows; when everything fits it stays out of the tab order.
 */
export function ScrollRegion({
  label,
  className = 'table-wrap',
  style,
  children,
}: {
  /** accessible name of the region, usually the table caption */
  label: string;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [overflows, setOverflows] = useState(false);

  // State is only set from observer callbacks, never synchronously in the effect.
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      setOverflows(el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1);
    };
    const resize = new ResizeObserver(update);
    resize.observe(el);
    // rows loading later change the content size without changing the box size
    const mutation = new MutationObserver(update);
    mutation.observe(el, { childList: true, subtree: true, characterData: true });
    return () => {
      resize.disconnect();
      mutation.disconnect();
    };
  }, []);

  return (
    <div
      ref={ref}
      className={className}
      style={style}
      role={overflows ? 'region' : undefined}
      aria-label={overflows ? label : undefined}
      tabIndex={overflows ? 0 : undefined}
    >
      {children}
    </div>
  );
}
