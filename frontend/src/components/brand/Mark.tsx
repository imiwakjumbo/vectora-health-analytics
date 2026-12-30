import { BRAND } from '../../brand/brand';

interface MarkProps {
  variant: 'square' | 'wordmark' | 'banner';
  /** intrinsic size used to reserve space (no layout shift); CSS controls the rendered size */
  intrinsic: { width: number; height: number };
  className?: string;
  sizes?: string;
}

/**
 * Approved brand assets only (originals or aspect-preserving derivatives). Width/height
 * attributes reserve the intrinsic ratio so the image is never stretched or squashed.
 */
export function Mark({ variant, intrinsic, className, sizes }: MarkProps) {
  const src =
    variant === 'square'
      ? BRAND.assets.square.sizes[512]
      : variant === 'wordmark'
        ? BRAND.assets.wordmark[900]
        : BRAND.assets.banner[1600];
  const srcSet =
    variant === 'square'
      ? [32, 180, 192, 512]
          .map((s) => `${BRAND.assets.square.sizes[s as 32 | 180 | 192 | 512]} ${s}w`)
          .join(', ')
      : undefined;
  return (
    <img
      src={src}
      srcSet={srcSet}
      sizes={sizes}
      width={intrinsic.width}
      height={intrinsic.height}
      alt={variant === 'square' ? '' : `${BRAND.name} - ${BRAND.tagline}`}
      className={className}
      decoding="async"
      draggable={false}
    />
  );
}

export function SquareMark({ size = 28, className }: { size?: number; className?: string }) {
  return (
    <img
      src={BRAND.assets.square.sizes[192]}
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      className={className ?? 'brand-square'}
      decoding="async"
      draggable={false}
    />
  );
}
