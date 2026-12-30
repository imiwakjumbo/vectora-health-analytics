import { lazy, Suspense, useEffect, useRef } from 'react';
import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom';
import { Footer } from './components/brand/Footer';
import { Header } from './components/brand/Header';
import { Page } from './components/ui/Primitives';
import { Loading } from './components/ui/State';
import { LookupsProvider } from './lib/LookupsProvider';

const OverviewPage = lazy(() =>
  import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage })),
);
const ExplorePage = lazy(() =>
  import('./pages/ExplorePage').then((m) => ({ default: m.ExplorePage })),
);
const ComparePage = lazy(() =>
  import('./pages/ComparePage').then((m) => ({ default: m.ComparePage })),
);
const TrendPage = lazy(() => import('./pages/TrendPage').then((m) => ({ default: m.TrendPage })));
const RelationshipsPage = lazy(() =>
  import('./pages/RelationshipsPage').then((m) => ({ default: m.RelationshipsPage })),
);
const ForecastPage = lazy(() =>
  import('./pages/ForecastPage').then((m) => ({ default: m.ForecastPage })),
);
const CoveragePage = lazy(() =>
  import('./pages/CoveragePage').then((m) => ({ default: m.CoveragePage })),
);
const InternationalPage = lazy(() =>
  import('./pages/InternationalPage').then((m) => ({ default: m.InternationalPage })),
);
const DataCatalogPage = lazy(() =>
  import('./pages/DataCatalogPage').then((m) => ({ default: m.DataCatalogPage })),
);
const MethodsPage = lazy(() =>
  import('./pages/MethodsPage').then((m) => ({ default: m.MethodsPage })),
);
const ExportsPage = lazy(() =>
  import('./pages/ExportsPage').then((m) => ({ default: m.ExportsPage })),
);
const AboutPage = lazy(() => import('./pages/AboutPage').then((m) => ({ default: m.AboutPage })));

function RouteAnnouncer() {
  const location = useLocation();
  useEffect(() => {
    window.setTimeout(() => {
      const node = document.querySelector<HTMLElement>('[data-route-announcer]');
      const heading = document.querySelector<HTMLElement>('main h1');
      if (node) node.textContent = heading?.textContent ?? location.pathname;
    }, 80);
  }, [location.pathname]);
  return null;
}

/**
 * Move keyboard focus to the main region after client-side navigation (WCAG 2.4.1). The first
 * render is a full page load, where focus must stay where the browser put it (the document), so
 * that Tab reaches the skip link first.
 */
function FocusManager() {
  const location = useLocation();
  const initial = useRef(true);
  useEffect(() => {
    if (initial.current) {
      initial.current = false;
      return;
    }
    const main = document.querySelector<HTMLElement>('main');
    if (main) main.focus({ preventScroll: true });
  }, [location.pathname]);
  return null;
}

export function App() {
  return (
    <BrowserRouter>
      <a className="skip-link" href="#main">
        Skip to main content
      </a>
      <RouteAnnouncer />
      <FocusManager />
      <LookupsProvider>
        <Header />
        <div data-route-announcer className="sr-only" aria-live="polite" aria-atomic="true" />
        <Suspense fallback={<Loading label="Loading page" />}>
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/explore" element={<ExplorePage />} />
            <Route path="/compare" element={<ComparePage />} />
            <Route path="/trends" element={<TrendPage />} />
            <Route path="/relationships" element={<RelationshipsPage />} />
            <Route path="/forecast" element={<ForecastPage />} />
            <Route path="/coverage" element={<CoveragePage />} />
            <Route path="/international" element={<InternationalPage />} />
            <Route path="/data" element={<DataCatalogPage />} />
            <Route path="/methods" element={<MethodsPage />} />
            <Route path="/exports" element={<ExportsPage />} />
            <Route path="/about" element={<AboutPage />} />
            <Route
              path="*"
              element={
                <Page
                  title="Page not found"
                  lead="The address does not match a page of this application."
                >
                  <p>
                    Use the navigation above or return to the <a href="/">overview</a>.
                  </p>
                </Page>
              }
            />
          </Routes>
        </Suspense>
        <Footer />
      </LookupsProvider>
    </BrowserRouter>
  );
}
