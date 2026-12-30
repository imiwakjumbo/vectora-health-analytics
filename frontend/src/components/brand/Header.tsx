import { useEffect, useId, useState } from 'react';
import { Link, NavLink, useLocation } from 'react-router-dom';
import { apiGet } from '../../api/client';
import type { Health } from '../../api/types';
import { BRAND } from '../../brand/brand';
import { NAV_ITEMS } from '../../brand/navigation';
import { Mark } from './Mark';

export function Header() {
  const [health, setHealth] = useState<Health | null>(null);
  const location = useLocation();

  useEffect(() => {
    const controller = new AbortController();
    apiGet<Health>('/health', undefined, { signal: controller.signal })
      .then((h) => {
        if (!controller.signal.aborted) setHealth(h);
      })
      .catch(() => {
        if (!controller.signal.aborted) setHealth(null);
      });
    return () => controller.abort();
  }, []);

  return (
    <header className="site-header">
      <div className="container">
        <Link to="/" className="brand-link" aria-label={`${BRAND.name} home`}>
          {/* transparent-background wordmark: navy lettering on a milk surface */}
          <Mark variant="wordmark" intrinsic={{ width: 900, height: 300 }} />
          <span className="sr-only">{BRAND.name}</span>
        </Link>
        <nav className="site-nav" aria-label="Primary">
          <ul>
            {NAV_ITEMS.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to}>{item.label}</NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="header-meta">
          API v{health?.version ?? '–'} ·{' '}
          <span className={health?.status === 'ok' ? 'badge observed' : 'badge not_published'}>
            {health ? (health.status === 'ok' ? 'healthy' : health.status) : 'status unavailable'}
          </span>
        </div>
        {/* keyed by route: the menu state resets on navigation without an effect */}
        <MobileNav key={location.pathname} />
      </div>
    </header>
  );
}

function MobileNav() {
  const [open, setOpen] = useState(false);
  const menuId = useId();
  // Disclosure navigation: the landmark exists on narrow screens whether or not the menu is
  // open, because the toggle sits inside it; only the links are hidden while it is closed.
  return (
    <nav className="site-nav-mobile" aria-label="Primary">
      <button
        type="button"
        className="btn ghost btn-sm site-nav-toggle"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((o) => !o)}
      >
        {open ? 'Close menu' : 'Menu'}
      </button>
      <div id={menuId} className="mobile-nav" hidden={!open}>
        <div className="container">
          <ul>
            {[
              ...NAV_ITEMS,
              { to: '/exports', label: 'Exports' },
              { to: '/about', label: 'About' },
            ].map((item) => (
              <li key={item.to}>
                <NavLink to={item.to}>{item.label}</NavLink>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </nav>
  );
}
