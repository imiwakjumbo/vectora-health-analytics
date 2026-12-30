/** API client: every call goes through the stable error envelope
 * { error: { code, message, request_id, details } }; query values are serialised
 * explicitly (repeated keys for lists, `true`/`false` for booleans, blanks dropped). */

export const API_PREFIX = '/api/v1';

export type QueryValue =
  string | number | boolean | null | undefined | ReadonlyArray<string | number>;

export interface ApiErrorPayload {
  code: string;
  message: string;
  request_id?: string;
  details?: unknown;
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly requestId: string | null;
  readonly details: unknown;

  constructor(status: number, payload: ApiErrorPayload) {
    super(payload.message);
    this.name = 'ApiError';
    this.code = payload.code;
    this.status = status;
    this.requestId = payload.request_id ?? null;
    this.details = payload.details;
  }
}

export function apiUrl(path: string, params?: Record<string, QueryValue>): string {
  const url = new URL(`${API_PREFIX}${path}`, window.location.origin);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value === null || value === undefined || value === '') continue;
    if (Array.isArray(value)) {
      // list parameters are comma-separated single query keys (e.g. geo_codes=E08..,E08..)
      const joined = value.filter((v) => v !== null && v !== undefined && v !== '').join(',');
      if (joined) url.searchParams.set(key, joined);
    } else {
      url.searchParams.append(key, typeof value === 'boolean' ? String(value) : String(value));
    }
  }
  return `${url.pathname}${url.search}`;
}

/** Build a relative API URL with query string; shared by fetches and CSV download links. */
export function csvUrl(path: string, params?: Record<string, QueryValue>): string {
  return apiUrl(path, params);
}

export async function apiGet<T>(
  path: string,
  params?: Record<string, QueryValue>,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(apiUrl(path, params), {
    headers: { Accept: 'application/json' },
    ...init,
  });
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    // the backend's stable envelope is { error: { code, message, request_id, details } };
    // a proxy or an upstream error may answer with a bare object, so both shapes are read
    const envelope = body as
      (Partial<ApiErrorPayload> & { error?: Partial<ApiErrorPayload> }) | null;
    const payload: Partial<ApiErrorPayload> =
      (envelope && typeof envelope.error === 'object' && envelope.error
        ? envelope.error
        : envelope) ?? {};
    throw new ApiError(response.status, {
      code: payload.code ?? 'HTTP_ERROR',
      message: payload.message ?? `Request failed with HTTP ${response.status}`,
      request_id: payload.request_id ?? response.headers.get('X-Request-ID') ?? undefined,
      details: payload.details ?? null,
    });
  }
  return body as T;
}

export function describeError(error: unknown): {
  title: string;
  detail: string;
  requestId: string | null;
  code: string;
} {
  if (error instanceof ApiError) {
    const extra = Array.isArray((error.details as { reasons?: unknown[] } | null)?.reasons)
      ? (error.details as { reasons: string[] }).reasons.join('; ')
      : '';
    return { title: error.message, detail: extra, requestId: error.requestId, code: error.code };
  }
  if (error instanceof Error) {
    return {
      title: 'Could not reach the VECTORA API.',
      detail: error.message,
      requestId: null,
      code: 'NETWORK',
    };
  }
  return {
    title: 'Something went wrong.',
    detail: String(error),
    requestId: null,
    code: 'UNKNOWN',
  };
}
