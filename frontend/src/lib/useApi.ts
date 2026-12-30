import { useCallback, useEffect, useRef, useState } from 'react';
import { apiGet, type QueryValue } from '../api/client';

export interface UseApiState<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
  /** increases on manual retry; pass `undefined` key to re-request */
  retry: () => void;
}

/**
 * Fetch JSON from the API whenever the key changes. Requests are aborted when superseded,
 * so stale responses never overwrite newer ones. Keys are stable strings: pass the fully
 * resolved path + params (serialised) as `key` so the request only re-runs when it changes.
 */
export function useApi<T>(
  key: string | null,
  path: string,
  params?: Record<string, QueryValue>,
): UseApiState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState<boolean>(key !== null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (key === null) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    setError(null);
    apiGet<T>(path, params, { signal: controller.signal })
      .then((body) => {
        if (active) {
          setData(body);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!active || (err instanceof DOMException && err.name === 'AbortError')) return;
        setError(err instanceof Error ? err : new Error(String(err)));
        setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
    // params are captured in `key` by the caller: one request per distinct key
  }, [key, attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  const lastData = useRef<T | null>(null);
  if (data !== null) lastData.current = data;
  return { data: data ?? lastData.current, error, loading, retry };
}
