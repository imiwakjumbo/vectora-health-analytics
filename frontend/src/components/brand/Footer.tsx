import { Link } from 'react-router-dom';
import { BRAND } from '../../brand/brand';
import { Mark } from './Mark';

export const NON_CLINICAL =
  'Research and portfolio use only. VECTORA is not clinical advice, not individual risk and not causal inference.';

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="container">
        <div>
          <Link to="/" aria-label={`${BRAND.name} home`}>
            <Mark
              variant="wordmark"
              intrinsic={{ width: 900, height: 300 }}
              className="brand-footer-mark"
            />
          </Link>
          <p>
            {BRAND.tagline}. UK-first public-health analytics: England local-authority depth (OHID
            Fingertips), source-aware Wales and Scotland coverage, and international context that is
            never mixed with UK local series.
          </p>
          <p className="xs muted">
            Code: MIT. Data remain under their source licences: OGL v3 (OHID, ONS, NHS Scotland,
            StatsWales / Welsh Government), CC BY 4.0 (World Bank).
          </p>
        </div>
        <nav aria-label="Footer">
          <h2>Explore</h2>
          <ul>
            <li>
              <Link to="/explore">Indicators by area</Link>
            </li>
            <li>
              <Link to="/compare">Compare areas</Link>
            </li>
            <li>
              <Link to="/trends">Trends</Link>
            </li>
            <li>
              <Link to="/relationships">Relationships</Link>
            </li>
            <li>
              <Link to="/forecast">Forecast evaluation</Link>
            </li>
            <li>
              <Link to="/international">International context</Link>
            </li>
          </ul>
        </nav>
        <nav aria-label="Documentation">
          <h2>Understand the data</h2>
          <ul>
            <li>
              <Link to="/coverage">UK coverage and gaps</Link>
            </li>
            <li>
              <Link to="/data">Data catalogue and provenance</Link>
            </li>
            <li>
              <Link to="/methods">Methods and definitions</Link>
            </li>
            <li>
              <Link to="/exports">CSV exports</Link>
            </li>
            <li>
              <Link to="/about">About VECTORA</Link>
            </li>
            <li>
              <a href={`${import.meta.env.VITE_API_DOCS_URL ?? '/api/v1/docs'}`}>
                API documentation
              </a>
            </li>
          </ul>
        </nav>
        <div className="fine">
          <p>
            <strong>Notice.</strong> {NON_CLINICAL} Missing, suppressed and not-published values are
            distinct from zero and are never imputed.
          </p>
          <p>
            Contains public sector information licensed under the Open Government Licence v3.0 (OHID
            Fingertips, Office for National Statistics, NHS Scotland, StatsWales) and World Bank
            data licensed under CC BY 4.0. Northern Ireland: register coverage only - no verified
            programmatic source is integrated in this release. Boundary changes (for example
            Barnsley and Sheffield, 1 April 2025) are retained with their codes.
          </p>
        </div>
      </div>
    </footer>
  );
}
