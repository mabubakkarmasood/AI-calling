import { Image, Link2, Mic, Store, Tag, Webhook } from 'lucide-react';
import { catalogLiveApiBlock, liveApiHomeSections } from '../data/liveApiContent';
import { getLiveApiHeroVisual } from '../data/liveApiHeroImages';
import LiveApiCapabilitySection from './LiveApiCapabilitySection';
import LiveApiSectionVisual from './LiveApiSectionVisual';
import '../styles/about-page.css';
import '../styles/live-api.css';

const blockIcons = {
  'whatsapp-webhook': Webhook,
  'whatsapp-image-search': Image,
  'whatsapp-audio-search': Mic,
} as const;

/** Intro: copy left, image right. Then webhook (reverse), image, audio alternating. */
const sectionReverse: Record<string, boolean> = {
  'whatsapp-webhook': true,
  'whatsapp-image-search': false,
  'whatsapp-audio-search': true,
};

export default function LiveApiSections() {
  const introVisual = getLiveApiHeroVisual('live-api-intro');

  return (
    <>
      <section id="live-api" className="ws-live-api-hero ws-hero ws-section">
        <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
        <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-hero-grid ws-hero-grid--v5 ws-live-api-hero__grid">
            <div className="ws-hero-copy ws-live-api-hero__copy">
              <p className="ws-live-api-hero__eyebrow">Live API</p>
              <h2 className="ws-hero-title">
                Connect your store admin to <span className="ws-gradient-text">live voice & chat</span>
              </h2>
              <p className="ws-hero-desc">
                Push products, prices, and offers from your panel. WhatsApp webhooks, catalog sync, and
                media search keep every agent aligned with what&apos;s live in your store.
              </p>
              <ul className="ws-live-api-hero__highlights">
                <li>
                  <Store className="h-4 w-4" aria-hidden />
                  Admin panel & catalog sync
                </li>
                <li>
                  <Tag className="h-4 w-4" aria-hidden />
                  Live discounts on calls & chat
                </li>
                <li>
                  <Link2 className="h-4 w-4" aria-hidden />
                  One pipeline for WhatsApp & voice
                </li>
              </ul>
              {catalogLiveApiBlock.endpoints?.length ? (
                <div
                  id="catalog-live-api"
                  className="ws-live-api-hero__endpoints ws-live-api-hero__endpoints--intro"
                >
                  <p className="ws-live-api-hero__endpoints-label">{catalogLiveApiBlock.title}</p>
                  {catalogLiveApiBlock.endpoints.map((ep) => (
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
            <LiveApiSectionVisual visual={introVisual} />
          </div>
        </div>
      </section>

      {liveApiHomeSections.map((block, index) => (
        <LiveApiCapabilitySection
          key={block.id}
          block={block}
          icon={blockIcons[block.id as keyof typeof blockIcons] ?? Link2}
          reverse={sectionReverse[block.id] ?? false}
          altBg={index % 2 === 0}
        />
      ))}
    </>
  );
}
