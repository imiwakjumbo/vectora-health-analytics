import { useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { type QueryValue, apiUrl } from '../api/client';

/** Serialise params to the stable key used by useApi (and by links). */
export function keyOf(path: string, params?: Record<string, QueryValue>): string {
  return apiUrl(path, params);
}

/** Read/write one URL search parameter; the URL is the page state (shareable, back/forward works). */
export function useParam(name: string, fallback: string): [string, (v: string) => void] {
  const [params, setParams] = useSearchParams();
  const value = params.get(name) ?? fallback;
  const set = useCallback(
    (v: string) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (v === '' || v === fallback) next.delete(name);
          else next.set(name, v);
          return next;
        },
        { replace: true },
      );
    },
    [name, fallback, setParams],
  );
  return [value, set];
}

export function useSetParams() {
  const [, setParams] = useSearchParams();
  return useCallback(
    (changes: Record<string, string | null>) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          for (const [k, v] of Object.entries(changes)) {
            if (v === null || v === '') next.delete(k);
            else next.set(k, v);
          }
          return next;
        },
        { replace: true },
      );
    },
    [setParams],
  );
}
