import type { ReactNode } from 'react';
import { BRAND } from '../../brand/brand';
import { Mark } from './Mark';

/** Landing hero: the approved 16:9 banner at its natural ratio, plus the site's headline copy. */
export function Hero({
  title,
  lead,
  children,
}: {
  title: string;
  lead: string;
  children?: ReactNode;
}) {
  return (
    <section className="hero" aria-labelledby="hero-title">
      <div className="container">
        <figure>
          <Mark
            variant="banner"
            intrinsic={{ width: 2172, height: 724 }}
            sizes="(min-width: 1240px) 1100px, 100vw"
          />
          <figcaption>
            {BRAND.name} - {BRAND.tagline} (approved brand banner, used unaltered)
          </figcaption>
        </figure>
        <div className="hero-copy">
          <div>
            <h1 id="hero-title">{title}</h1>
            <p>{lead}</p>
            {children}
          </div>
          <div className="notice" role="note">
            <strong>Notice.</strong> Research and portfolio use only. Not clinical advice;
            correlation is not causation. England-only series are never presented as UK-wide.
          </div>
        </div>
      </div>
    </section>
  );
}
