// Brand integration at component level: the three approved assets, their paths and ratios.
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { afterEach } from 'vitest';
import { BRAND, ORIGINAL_ASSETS } from '../../brand/brand';
import { NAV_ITEMS } from '../../brand/navigation';
import { Footer } from './Footer';
import { Header } from './Header';
import { Hero } from './Hero';

afterEach(() => {
  vi.unstubAllGlobals();
});

const wrap = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe('BRAND constants', () => {
  it('name the three original assets and their derivatives', () => {
    expect(ORIGINAL_ASSETS).toEqual([
      '/brand/originals/Vectora_logo-1;1.png',
      '/brand/originals/Vectora_banner-16;9.png',
      '/brand/originals/transparent_background_logo_the_same_vectoratm.png',
    ]);
    expect(BRAND.assets.square.sizes[32]).toBe('/brand/vectora-square-32.png');
    expect(BRAND.assets.banner[1600]).toBe('/brand/vectora-banner-1600.png');
    expect(BRAND.assets.wordmark[900]).toBe('/brand/vectora-wordmark-900.png');
  });
});

describe('Header', () => {
  it('shows the transparent wordmark as the home link and a Primary navigation landmark', () => {
    wrap(<Header />);
    const banner = screen.getByRole('banner');
    const home = within(banner).getByRole('link', { name: `${BRAND.name} home` });
    const mark = within(home).getByRole('img');
    expect(mark).toHaveAttribute('src', '/brand/vectora-wordmark-900.png');
    expect(Number(mark.getAttribute('width')) / Number(mark.getAttribute('height'))).toBeCloseTo(
      3,
      5,
    );
    expect(mark).toHaveAccessibleName(`${BRAND.name} - ${BRAND.tagline}`);
    // two Primary landmarks exist in the DOM (desktop bar and mobile menu); CSS shows one
    const nav = within(banner).getAllByRole('navigation', { name: 'Primary' })[0];
    for (const item of NAV_ITEMS) {
      expect(within(nav).getByRole('link', { name: item.label })).toHaveAttribute('href', item.to);
    }
  });

  it('keeps a second Primary landmark for the mobile disclosure menu (closed by default)', () => {
    wrap(<Header />);
    const navs = screen.getAllByRole('navigation', { name: 'Primary' });
    expect(navs).toHaveLength(2);
    const toggle = screen.getByRole('button', { name: 'Menu' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    const panel = document.getElementById(toggle.getAttribute('aria-controls')!)!;
    expect(panel).toHaveAttribute('hidden');
  });

  it('reports API health from the status endpoint', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(new Response(JSON.stringify({ status: 'ok', version: '1.2.3' }))),
      ),
    );
    wrap(<Header />);
    expect(await screen.findByText('API v1.2.3 ·')).toBeInTheDocument();
    expect(screen.getByText('healthy')).toBeInTheDocument();
  });
});

describe('Footer', () => {
  it('repeats the transparent wordmark, the licence statement and the non-clinical notice', () => {
    wrap(<Footer />);
    const footer = screen.getByRole('contentinfo');
    const mark = within(footer).getByRole('img');
    expect(mark).toHaveAttribute('src', '/brand/vectora-wordmark-900.png');
    expect(footer).toHaveTextContent('Code: MIT');
    expect(footer).toHaveTextContent('not causal inference');
    expect(footer).toHaveTextContent('never imputed');
    expect(within(footer).getByRole('navigation', { name: 'Documentation' })).toBeInTheDocument();
  });
});

describe('Hero', () => {
  it('places the approved banner at its natural 3:1 ratio as the landing identity', () => {
    wrap(
      <Hero title="Headline" lead="Lead paragraph">
        <p>children</p>
      </Hero>,
    );
    const img = screen.getByRole('img', { name: `${BRAND.name} - ${BRAND.tagline}` });
    expect(img).toHaveAttribute('src', '/brand/vectora-banner-1600.png');
    expect(Number(img.getAttribute('width')) / Number(img.getAttribute('height'))).toBeCloseTo(
      2172 / 724,
      5,
    );
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Headline');
    expect(screen.getByRole('note')).toHaveTextContent('Not clinical advice');
  });
});
