import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, apiGet, apiUrl, csvUrl, describeError } from './client';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('apiUrl', () => {
  it('prefixes the stable API path and leaves no query string when there are no parameters', () => {
    expect(apiUrl('/health')).toBe('/api/v1/health');
    expect(apiUrl('/indicators', { limit: undefined, q: null, nation: '' })).toBe(
      '/api/v1/indicators',
    );
  });

  it('serialises lists as one comma-separated key, booleans as true/false, blanks dropped', () => {
    expect(
      apiUrl('/trends', {
        indicator_id: 'DEMO_SYNTHETIC:life-expectancy',
        geo_codes: ['E06000001', 'E06000002', ''],
        period_range: 1,
        include_ci: true,
        nation: undefined,
      }),
    ).toBe(
      '/api/v1/trends?indicator_id=DEMO_SYNTHETIC%3Alife-expectancy&geo_codes=E06000001%2CE06000002&period_range=1&include_ci=true',
    );
  });

  it('csvUrl shares the serialisation so export links match the on-screen selection', () => {
    expect(csvUrl('/exports/comparison.csv', { period_start: 2023, period_range: 3 })).toBe(
      '/api/v1/exports/comparison.csv?period_start=2023&period_range=3',
    );
  });
});

describe('apiGet error handling', () => {
  const envelope = {
    error: {
      code: 'NOT_COMPARABLE',
      message: 'Indicators are not comparable',
      request_id: 'ab12cd34',
      details: { reasons: ['different units'] },
    },
  };

  it('unwraps the backend envelope into an ApiError and describes it', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(new Response(JSON.stringify(envelope), { status: 409 }))),
    );
    const err = await apiGet('/associations').catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({
      code: 'NOT_COMPARABLE',
      status: 409,
      requestId: 'ab12cd34',
      message: 'Indicators are not comparable',
    });
    expect(describeError(err)).toEqual({
      title: 'Indicators are not comparable',
      detail: 'different units',
      requestId: 'ab12cd34',
      code: 'NOT_COMPARABLE',
    });
  });

  it('accepts a bare error object (proxy or upstream) and falls back to the X-Request-ID header', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify({ code: 'BAD_GATEWAY', message: 'upstream down' }), {
            status: 502,
            headers: { 'content-type': 'application/json', 'X-Request-ID': 'hdr-1' },
          }),
        ),
      ),
    );
    const err = await apiGet('/overview').catch((e: unknown) => e);
    expect(err).toMatchObject({ code: 'BAD_GATEWAY', requestId: 'hdr-1' });
  });

  it('reports the HTTP status when the body is not JSON', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(new Response('<html>oops</html>', { status: 500 }))),
    );
    const err = await apiGet('/overview').catch((e: unknown) => e);
    expect(err).toMatchObject({ code: 'HTTP_ERROR', message: 'Request failed with HTTP 500' });
  });

  it('returns the parsed body on success', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(new Response(JSON.stringify({ status: 'ok' }), { status: 200 }))),
    );
    await expect(apiGet<{ status: string }>('/health')).resolves.toEqual({ status: 'ok' });
  });
});
