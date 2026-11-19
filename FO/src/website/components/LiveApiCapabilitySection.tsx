import type { LucideIcon } from 'lucide-react';
import type { LiveApiCapabilityBlock } from '../data/liveApiContent';
import { getLiveApiHeroVisual } from '../data/liveApiHeroImages';
import LiveApiSectionVisual from './LiveApiSectionVisual';

type Props = {
  block: LiveApiCapabilityBlock;
  icon: LucideIcon;
  reverse?: boolean;
  altBg?: boolean;
};

export default function LiveApiCapabilitySection({ block, icon: Icon, reverse, altBg }: Props) {
  const visual = getLiveApiHeroVisual(block.id);

  return (
    <section
      id={block.id}
      className={`ws-live-api-hero ws-hero ws-section${altBg ? ' ws-live-api-hero--alt' : ''}`}
    >
      <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
      <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div
          className={`ws-hero-grid ws-hero-grid--v5 ws-live-api-hero__grid${reverse ? ' ws-hero-grid--reverse' : ''}`}
        >
          <div className="ws-hero-copy ws-live-api-hero__copy">
            <span className="ws-live-api-hero__icon-wrap" aria-hidden>
              <Icon className="h-6 w-6" strokeWidth={1.75} />
            </span>
            <h2 className="ws-hero-title ws-live-api-hero__title">{block.title}</h2>
            <p className="ws-hero-desc">{block.description}</p>
            {block.bullets?.length ? (
              <ul className="ws-live-api-hero__bullets">
                {block.bullets.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            ) : null}
            {block.endpoints?.length ? (
              <div className="ws-live-api-hero__endpoints">
                <p className="ws-live-api-hero__endpoints-label">Endpoints</p>
                {block.endpoints.map((ep) => (
                  <div key={`${ep.method}-${ep.path}`} className="ws-live-api__route">
                    <span className={`ws-live-api__method ws-live-api__method--${ep.method.toLowerCase()}`}>
                      {ep.method}
                    </span>
                    <code className="ws-live-api__path">{ep.path}</code>
                    {ep.note ? <span className="ws-live-api__route-note">{ep.note}</span> : null}
                  </div>
                ))}
              </div>
            ) : null}
          </div>
          <LiveApiSectionVisual visual={visual} />
        </div>
      </div>
    </section>
  );
}
