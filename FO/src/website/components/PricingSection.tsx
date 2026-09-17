import { useRef, useState } from 'react';
import { motion, useInView } from 'framer-motion';
import { Check, Sparkles } from 'lucide-react';
import { cn } from '../../lib/utils';
import { pricingPlans } from '../data/homeContent';

export default function PricingSection() {
  const [yearly, setYearly] = useState(true);
  const sectionRef = useRef<HTMLElement>(null);
  const inView = useInView(sectionRef, { once: true, margin: '-80px' });

  return (
    <section
      ref={sectionRef}
      id="pricing"
      className="ws-pricing-section ws-section px-4 py-20 sm:px-6 lg:py-28"
    >
      <div className="ws-pricing-section__glow" aria-hidden />

      <div className="relative mx-auto max-w-7xl">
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
            Start free, upgrade when your call volume grows. No hidden fees — voice, WhatsApp, and
            campaigns in every tier.
          </p>

          <div className="ws-pricing-toggle">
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
        </motion.div>

        <div className="grid gap-6 lg:grid-cols-3 lg:gap-5">
          {pricingPlans.map((plan, index) => {
            const price = yearly ? plan.yearlyPrice : plan.monthlyPrice;
            const period = yearly ? '/mo billed yearly' : '/month';

            return (
              <motion.article
                key={plan.id}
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
                  <p className="ws-pricing-card__desc">{plan.description}</p>
                </div>

                <div className="ws-pricing-card__price-wrap">
                  <motion.p
                    key={`${plan.id}-${yearly}`}
                    className="ws-pricing-card__price"
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.28 }}
                  >
                    {price}
                  </motion.p>
                  <p className="ws-pricing-card__period">{period}</p>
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

        <motion.p
          className="ws-text-muted mt-8 text-center text-sm"
          initial={{ opacity: 0 }}
          animate={inView ? { opacity: 1 } : {}}
          transition={{ duration: 0.5, delay: 0.35 }}
        >
          All plans include SSL, role-based access, and usage analytics. Enterprise adds custom SLA,
          dedicated onboarding, and volume discounts.
        </motion.p>
      </div>
    </section>
  );
}
