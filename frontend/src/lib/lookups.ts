import { createContext, useContext, useEffect, useState } from 'react';
import { apiGet } from '../api/client';
import type { GeographyList, IndicatorOut } from '../api/types';
import { SOURCE_LABEL, titleCaseSlug } from './format';

export interface Lookups {
  indicators: IndicatorOut[] | null;
  byId: Map<string, IndicatorOut>;
  loading: boolean;
  error: Error | null;
}

export const LookupsContext = createContext<Lookups>({
  indicators: null,
  byId: new Map(),
  loading: true,
  error: null,
});

export function useLookups(): Lookups {
  return useContext(LookupsContext);
}

export interface Option {
  value: string;
  label: string;
  group?: string;
}

export function indicatorOptions(
  indicators: IndicatorOut[] | null,
  filter?: (i: IndicatorOut) => boolean,
): Option[] {
  return (indicators ?? [])
    .filter((i) => (filter ? filter(i) : true))
    .map((i) => ({
      value: i.indicator_id,
      label: `${i.name}${i.unit ? ` (${i.unit})` : ''}`,
      group: SOURCE_LABEL[i.source_code] ?? titleCaseSlug(i.source_code),
    }));
}

export interface GeographyLookup {
  data: GeographyList | null;
  error: Error | null;
  loading: boolean;
}

export function useGeographies(nation: string | null, geoType = 'upper_tier_la'): GeographyLookup {
  const [state, setState] = useState<{
    nation: string;
    geoType: string;
    data: GeographyList;
  } | null>(null);
  const [error, setError] = useState<Error | null>(null);
  useEffect(() => {
    if (!nation) return;
    const controller = new AbortController();
    apiGet<GeographyList>(
      '/geographies',
      { nation, geo_type: geoType, page_size: 500 },
      { signal: controller.signal },
    )
      .then((data) => {
        if (!controller.signal.aborted) setState({ nation, geoType, data });
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === 'AbortError') return;
        setError(e instanceof Error ? e : new Error(String(e)));
      });
    return () => controller.abort();
  }, [nation, geoType]);
  // data is only exposed once it belongs to the current selection (no stale flash)
  const data = state && state.nation === nation && state.geoType === geoType ? state.data : null;
  return { data, error, loading: nation !== null && data === null && error === null };
}

/** The indicator to show when the URL names none: the flagship English series when present, else the first. */
export function preferredIndicator(
  options: Option[],
  param: string,
  byId: Map<string, IndicatorOut>,
  nation: string,
): string {
  const picked = byId.get(param);
  if (picked && picked.nation_scope === nation) return param;
  const flagship = options.find((o) => o.value === 'OHID_FINGERTIPS:90366');
  return flagship?.value ?? options[0]?.value ?? '';
}
