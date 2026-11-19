import { useEffect, useRef, useState } from 'react';
import { motion, useInView } from 'framer-motion';
import { Check, Loader2, Sparkles } from 'lucide-react';
import { cn } from '../../lib/utils';
import PricingCompareModal from './PricingCompareModal';
import {
  fetchWebsitePricingPackages,
  formatWebsitePrice,
  WebsitePricingFetchError,
  type WebsitePricingPackage,
} from '../lib/websitePricingApi';

export default function PricingSection() {
  const [yearly, setYearly] = useState(true);
  const [compareOpen, setCompareOpen] = useState(false);
  const [compareHighlightSlug, setCompareHighlightSlug] = useState<string | undefined>();
  const [packages, setPackages] = useState<WebsitePricingPackage[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const sectionRef = useRef<HTMLElement>(null);
  const inView = useInView(sectionRef, { once: true, margin: '-80px' });

  useEffect(() => {
    let cancelled = false;
    fetchWebsitePricingPackages()
      .then((list) => {
        if (!cancelled) {
          setPackages(list);
          setLoadError(null);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setPackages([]);
          if (err instanceof WebsitePricingFetchError && err.status === 404) {
            setLoadError(
              'Pricing API is not available on the server. Restart the backend (docker compose restart backend), then hard-refresh this page.',
            );
          } else {
            setLoadError('Could not load pricing packages. Check that the API is running and try again.');
          }
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section
      ref={sectionRef}
      id="pricing"
      className="ws-pricing-section ws-section ws-home-section-pad"
    >
      <div className="ws-pricing-section__glow" aria-hidden />

      <div className="relative mx-auto max-w-7xl px-4 sm:px-6">
        <motion.div
          className="mb-12 text-center lg:mb-14"
          initial={{ opacity: 0, y: 24 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.5 }}
        >
          <p className="ws-pricing-section__eyebrow">Pricing</p>
          <h2 className="text-3xl font-bold sm:text-4xl">
            Plans that <span className="ws-gradient-text">scale with you</span>
          </h2>
          <p className="ws-text-muted mx-auto mt-4 max-w-2xl text-lg">
            Start where you are today voice, chat, and campaigns in one place. Pick monthly or yearly whenever it
            suits you.
          </p>

          {packages.length > 0 && (
            <div className="ws-pricing-toggle mt-8">
              <button
                type="button"
                className={cn(!yearly && 'ws-pricing-toggle__btn--active')}
                onClick={() => setYearly(false)}
              >
                Monthly
              </button>
              <button
                type="button"
                className={cn(yearly && 'ws-pricing-toggle__btn--active')}
                onClick={() => setYearly(true)}
              >
                Yearly
                <span className="ws-pricing-toggle__badge">Save 20%</span>
              </button>
              <motion.span
                className="ws-pricing-toggle__indicator"
                animate={{ x: yearly ? '100%' : '0%' }}
                transition={{ type: 'spring', stiffness: 380, damping: 28 }}
              />
            </div>
          )}
        </motion.div>

        {loading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-10 w-10 animate-spin text-blue-600" />
          </div>
        ) : loadError ? (
          <p className="ws-text-muted text-center py-16 text-sm max-w-xl mx-auto">{loadError}</p>
        ) : packages.length === 0 ? (
          <p className="ws-text-muted text-center py-16 text-sm">
            No packages are published on the website yet. In Admin → Packages, set{' '}
            <strong>Website</strong> to <strong>On</strong> for each plan you want visitors to see, then refresh
            this page.
          </p>
        ) : (
          <div
            className={cn(
              'grid gap-6 lg:gap-5',
              packages.length >= 3 ? 'lg:grid-cols-3' : packages.length === 2 ? 'lg:grid-cols-2' : 'lg:grid-cols-1 max-w-lg mx-auto',
            )}
          >
            {packages.map((plan, index) => {
              const price = yearly
                ? formatWebsitePrice(plan.yearly_amount, plan.is_custom_price)
                : formatWebsitePrice(plan.monthly_amount, plan.is_custom_price);
              const period = yearly ? '/mo billed yearly' : '/month';

              return (
                <motion.article
                  key={plan.slug}
                  className={cn('ws-pricing-card', plan.featured && 'ws-pricing-card--featured')}
                  initial={{ opacity: 0, y: 28 }}
                  animate={inView ? { opacity: 1, y: 0 } : {}}
                  transition={{ duration: 0.5, delay: 0.1 + index * 0.08 }}
                  whileHover={{ y: plan.featured ? -6 : -4 }}
                >
                  {plan.featured && (
                    <div className="ws-pricing-card__badge">
                      <Sparkles className="h-3.5 w-3.5" />
                      Most popular
                    </div>
                  )}

                  <div className="ws-pricing-card__head">
                    <h3 className="ws-pricing-card__name">{plan.name}</h3>
                    {plan.description ? (
                      <p className="ws-pricing-card__desc">{plan.description}</p>
                    ) : null}
                  </div>

                  <div className="ws-pricing-card__price-wrap">
                    <div className="ws-pricing-card__price-row">
                      <div>
                        <motion.p
                          key={`${plan.slug}-${yearly}`}
                          className="ws-pricing-card__price"
                          initial={{ opacity: 0, y: 8 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.28 }}
                        >
                          {price}
                        </motion.p>
                        {!plan.is_custom_price && (
                          <p className="ws-pricing-card__period">{period}</p>
                        )}
                      </div>
                      <button
                        type="button"
                        className="ws-pricing-card__more-info"
                        onClick={() => {
                          setCompareHighlightSlug(plan.slug);
                          setCompareOpen(true);
                        }}
                      >
                        More info
                      </button>
                    </div>
                  </div>

                  <ul className="ws-pricing-card__features">
                    {plan.features.map((feature) => (
                      <li key={feature}>
                        <Check className="h-4 w-4 shrink-0" strokeWidth={2.5} />
                        <span>{feature}</span>
                      </li>
                    ))}
                  </ul>

                  <a
                    href={plan.href}
                    className={cn(
                      'ws-pricing-card__cta',
                      plan.featured ? 'ws-btn-primary' : 'ws-pricing-card__cta--ghost',
                    )}
                  >
                    {plan.cta}
                  </a>
                </motion.article>
              );
            })}
          </div>
        )}

        {packages.length > 0 && (
          <motion.p
            className="ws-text-muted mt-8 text-center text-sm"
            initial={{ opacity: 0 }}
            animate={inView ? { opacity: 1 } : {}}
            transition={{ duration: 0.5, delay: 0.35 }}
          >
            All plans include SSL, role-based access, and usage analytics. Enterprise adds custom
            SLA, dedicated onboarding, and volume discounts.
          </motion.p>
        )}
      </div>

      <PricingCompareModal
        open={compareOpen}
        onClose={() => setCompareOpen(false)}
        highlightPlanSlug={compareHighlightSlug}
      />
    </section>
  );
}
