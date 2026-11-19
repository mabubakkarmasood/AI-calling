import { platformFeatures } from '../data/platformFeatures';

type AutomateScaleSectionProps = {
  featureBasePath?: string;
};

export default function AutomateScaleSection({ featureBasePath = '/features' }: AutomateScaleSectionProps) {
  return (
    <section id="platform-features" className="ws-section ws-automate-scale px-4 pb-0 pt-6 sm:px-6 lg:pt-8">
      <div className="mx-auto max-w-7xl">
        <div className="ws-v2-features__title ws-automate-scale__head">
          <h2 className="text-2xl font-bold sm:text-[1.75rem]">
            Everything You Need to <span className="ws-gradient-text">Automate</span> and{' '}
            <span className="ws-gradient-text">Scale</span>
          </h2>
          <p className="ws-v2-features__sub mt-1 text-sm sm:text-base">
            A complete platform for conversations, data and growth — all in one place.
          </p>
        </div>

        <div className="ws-v2-features__grid">
          {platformFeatures.map(({ slug, title, tagline, icon: Icon, accentColor }) => (
            <a
              key={slug}
              href={`${featureBasePath}/${slug}`}
              target="_blank"
              rel="noopener noreferrer"
              className="ws-v2-features__card ws-v2-features__card--link"
            >
              <div className="ws-v2-features__card-main">
                <div
                  className="ws-v2-features__icon"
                  style={{ color: accentColor, background: `${accentColor}18` }}
                >
                  <Icon size={18} strokeWidth={2} />
                </div>
                <div className="ws-v2-features__card-copy">
                  <strong>{title}</strong>
                  <span>{tagline}</span>
                </div>
              </div>
              <span className="ws-v2-features__more">View more</span>
            </a>
          ))}
        </div>
      </div>
    </section>
  );
}
