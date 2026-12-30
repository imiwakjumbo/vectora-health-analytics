import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { apiGet } from '../api/client';
import type { IndicatorList, IndicatorOut } from '../api/types';
import { LookupsContext, type Lookups } from './lookups';

/** Loads the whole indicator catalogue once (25 indicators; page_size cap 500) and shares it. */
export function LookupsProvider({ children }: { children: ReactNode }) {
  const [indicators, setIndicators] = useState<IndicatorOut[] | null>(null);
  const [error, setError] = useState<Error | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    apiGet<IndicatorList>(
      '/indicators',
      { page_size: 500, with_coverage: true },
      { signal: controller.signal },
    )
      .then((page) => {
        if (!controller.signal.aborted) setIndicators(page.items as IndicatorOut[]);
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === 'AbortError') return;
        setError(e instanceof Error ? e : new Error(String(e)));
      });
    return () => controller.abort();
  }, []);
  const value = useMemo<Lookups>(
    () => ({
      indicators,
      byId: new Map((indicators ?? []).map((i) => [i.indicator_id, i])),
      loading: indicators === null && error === null,
      error,
    }),
    [indicators, error],
  );
  return <LookupsContext.Provider value={value}>{children}</LookupsContext.Provider>;
}
