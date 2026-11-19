import { useEffect, useState } from 'react';
import type { LucideIcon } from 'lucide-react';
import { featureHeroFallbackImage } from '../data/featureHeroImages';

type FeatureHeroVisualProps = {
  title: string;
  tagline: string;
  icon: LucideIcon;
  accentColor: string;
  imageUrl: string;
  illustration?: boolean;
};

export default function FeatureHeroVisual({
  title,
  tagline,
  icon: Icon,
  accentColor,
  imageUrl,
  illustration,
}: FeatureHeroVisualProps) {
  const [src, setSrc] = useState(imageUrl);

  useEffect(() => {
    setSrc(imageUrl);
  }, [imageUrl]);

  if (illustration) {
    return (
      <div className="ws-feature-hero-visual ws-feature-hero-visual--illustration" aria-hidden>
        <img
          src={src}
          alt=""
          className="ws-feature-hero-visual__illustration-img"
          loading="eager"
          decoding="async"
          onError={() => {
            if (src !== featureHeroFallbackImage) {
              setSrc(featureHeroFallbackImage);
            }
          }}
        />
      </div>
    );
  }

  return (
    <div className="ws-about-hero-visual ws-feature-hero-visual" aria-hidden>
      <div className="ws-about-hero-visual__frame">
        <img
          src={src}
          alt=""
          className="ws-about-hero-visual__photo"
          loading="eager"
          decoding="async"
          onError={() => {
            if (src !== featureHeroFallbackImage) {
              setSrc(featureHeroFallbackImage);
            }
          }}
        />
        <div
          className="ws-feature-hero-visual__icon-badge"
          style={{ background: `${accentColor}22`, color: accentColor, borderColor: `${accentColor}44` }}
        >
          <Icon size={22} strokeWidth={2} aria-hidden />
        </div>
        <div className="ws-about-hero-visual__float ws-about-hero-visual__float--channels">
          <span className="ws-about-hero-visual__float-label">Platform module</span>
          <strong>{title}</strong>
        </div>
        <div className="ws-about-hero-visual__float ws-about-hero-visual__float--agents">
          <span className="ws-about-hero-visual__float-label">Built for</span>
          <strong>{tagline}</strong>
        </div>
      </div>
    </div>
  );
}
