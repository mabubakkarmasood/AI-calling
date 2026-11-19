import { useState } from 'react';
import type { LiveApiHeroVisualMeta } from '../data/liveApiHeroImages';

const FALLBACK_PHOTO =
  'https://images.unsplash.com/photo-1551434678-e076c223a692?w=960&h=720&fit=crop&q=80';

type Props = {
  visual: LiveApiHeroVisualMeta;
};

export default function LiveApiSectionVisual({ visual }: Props) {
  const [src, setSrc] = useState(visual.photo);
  const isIllustration = Boolean(visual.illustration);

  return (
    <div
      className={`ws-about-hero-visual ws-live-api-hero-visual${isIllustration ? ' ws-live-api-hero-visual--illustration' : ''}`}
      aria-hidden
    >
      <div className="ws-about-hero-visual__frame">
        <img
          src={src}
          alt=""
          className="ws-about-hero-visual__photo"
          style={visual.photoObjectPosition ? { objectPosition: visual.photoObjectPosition } : undefined}
          loading={visual.eager ? 'eager' : 'lazy'}
          decoding="async"
          onError={() => setSrc(FALLBACK_PHOTO)}
        />
        {!isIllustration ? (
          <>
            <div className="ws-about-hero-visual__float ws-about-hero-visual__float--channels">
              <span className="ws-about-hero-visual__float-label">{visual.primaryFloat.label}</span>
              <strong>{visual.primaryFloat.strong}</strong>
            </div>
            <div className="ws-about-hero-visual__float ws-about-hero-visual__float--agents">
              <span className="ws-about-hero-visual__float-label">{visual.secondaryFloat.label}</span>
              <strong>{visual.secondaryFloat.strong}</strong>
            </div>
            {visual.showAvatars ? (
              <div className="ws-about-hero-visual__avatars">
                <span />
                <span />
                <span />
                <span className="ws-about-hero-visual__avatars-more">+</span>
              </div>
            ) : null}
          </>
        ) : null}
      </div>
    </div>
  );
}
