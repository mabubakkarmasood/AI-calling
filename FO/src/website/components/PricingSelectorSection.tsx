import { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Check, Sparkles } from 'lucide-react';
import { cn } from '../../lib/utils';
import { pricingPlans } from '../data/homeContent';

const defaultPlanId = pricingPlans.find((p) => p.featured)?.id ?? pricingPlans[0].id;

export default function PricingSelectorSection() {
  const [yearly, setYearly] = useState(true);
  const [selectedId, setSelectedId] = useState(defaultPlanId);

  const selected = useMemo(
    () => pricingPlans.find((p) => p.id === selectedId) ?? pricingPlans[0],
    [selectedId],
  );

  const price = yearly ? selected.yearlyPrice : selected.monthlyPrice;
  const period = yearly ? 'per month, billed yearly' : 'per month';

  return (
    <section
      id="pricing-selector"
      className="ws-section ws-pricing-selector-section px-4 py-16 sm:px-6 lg:py-24"
      aria-label="Pricing plans — sidebar layout"
    >
      <div className="mx-auto max-w-7xl">
        <div className="mb-10 text-center lg:mb-12">
          <p className="ws-pricing-section__eyebrow">Pricing (layout B)</p>
          <h2 className="text-3xl font-bold sm:text-4xl">
            Choose the plan that <span className="ws-gradient-text">fits you</span>
          </h2>
          <p className="ws-text-muted mx-auto mt-4 max-w-2xl text-lg">
            Select a package on the left to see full details. Toggle monthly or yearly anytime.
          </p>
        </div>

        <div className="ws-pricing-selector__toolbar">
          <div className="ws-pricing-toggle ws-pricing-selector__toggle">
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
        </div>

        <div className="ws-pricing-selector__layout">
          <nav className="ws-pricing-selector__list" aria-label="Pricing packages">
            {pricingPlans.map((plan) => {
              const isActive = plan.id === selectedId;
              const listPrice = yearly ? plan.yearlyPrice : plan.monthlyPrice;

              return (
                <button
                  key={plan.id}
                  type="button"
                  className={cn(
                    'ws-pricing-selector__tab',
                    isActive && 'ws-pricing-selector__tab--active',
                    plan.featured && 'ws-pricing-selector__tab--featured',
                  )}
                  onClick={() => setSelectedId(plan.id)}
                  aria-current={isActive ? 'true' : undefined}
                >
                  <span className="ws-pricing-selector__tab-top">
                    <span className="ws-pricing-selector__tab-name">{plan.name}</span>
                    {plan.featured && (
                      <span className="ws-pricing-selector__tab-chip">
                        <Sparkles className="h-3 w-3" aria-hidden />
                        Popular
                      </span>
                    )}
                  </span>
                  <span className="ws-pricing-selector__tab-price">{listPrice}</span>
                  <span className="ws-pricing-selector__tab-hint">{plan.description}</span>
                </button>
              );
            })}
          </nav>

          <div className="ws-pricing-selector__panel">
            <AnimatePresence mode="wait">
              <motion.div
                key={`${selected.id}-${yearly}`}
                className="ws-pricing-selector__panel-inner"
                initial={{ opacity: 0, x: 12 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: -8 }}
                transition={{ duration: 0.28, ease: 'easeOut' }}
              >
                <div className="ws-pricing-selector__panel-head">
                  <div>
                    {selected.featured && (
                      <p className="ws-pricing-selector__panel-badge">
                        <Sparkles className="h-3.5 w-3.5" />
                        Most popular
                      </p>
                    )}
                    <h3 className="ws-pricing-selector__panel-title">{selected.name}</h3>
                    <p className="ws-pricing-selector__panel-desc">{selected.description}</p>
                  </div>
                  <div className="ws-pricing-selector__panel-price-block">
                    <p className="ws-pricing-selector__panel-price">{price}</p>
                    <p className="ws-pricing-selector__panel-period">{period}</p>
                  </div>
                </div>

                <div className="ws-pricing-selector__panel-body">
                  <p className="ws-pricing-selector__includes">What&apos;s included</p>
                  <ul className="ws-pricing-selector__features">
                    {selected.features.map((feature) => (
                      <li key={feature}>
                        <Check className="h-4 w-4 shrink-0" strokeWidth={2.5} />
                        <span>{feature}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="ws-pricing-selector__panel-foot">
                  <a
                    href={selected.href}
                    className={cn(
                      'ws-pricing-selector__buy ws-btn-primary ws-btn-pill',
                      selected.featured && 'ws-pricing-selector__buy--featured',
                    )}
                  >
                    {selected.cta}
                  </a>
                </div>
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </div>
    </section>
  );
}
