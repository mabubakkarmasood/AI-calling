import { useRef, useState } from 'react';
import { AnimatePresence, motion, useInView } from 'framer-motion';
import {
  ChevronDown,
  Gift,
  HelpCircle,
  MessageCircle,
  ShieldCheck,
  Sparkles,
  type LucideIcon,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { faqs } from '../data/homeContent';

const faqIcons: LucideIcon[] = [Sparkles, HelpCircle, Gift, MessageCircle, ShieldCheck];

export default function FaqSection() {
  const [open, setOpen] = useState<number | null>(0);
  const sectionRef = useRef<HTMLElement>(null);
  const inView = useInView(sectionRef, { once: true, margin: '-80px' });

  return (
    <section ref={sectionRef} className="ws-faq-section ws-section px-4 py-20 sm:px-6 lg:py-28">
      <div className="ws-faq-section__glow" aria-hidden />

      <div className="relative mx-auto max-w-6xl">
        <div className="grid gap-12 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:items-start lg:gap-16">
          <motion.div
            className="ws-faq-section__intro lg:sticky lg:top-28"
            initial={{ opacity: 0, y: 24 }}
            animate={inView ? { opacity: 1, y: 0 } : {}}
            transition={{ duration: 0.5 }}
          >
            <p className="ws-faq-section__eyebrow">Support</p>
            <h2 className="text-3xl font-bold sm:text-4xl">
              Frequently asked <span className="ws-gradient-text">questions</span>
            </h2>
            <p className="ws-text-muted mt-4 max-w-md text-lg leading-relaxed">
              Quick answers about setup, channels, security, and getting started with Advancall.
            </p>

            <div className="ws-faq-section__stats">
              <div className="ws-faq-section__stat">
                <span className="ws-faq-section__stat-value">{faqs.length}</span>
                <span className="ws-faq-section__stat-label">Core topics covered</span>
              </div>
              <div className="ws-faq-section__stat">
                <span className="ws-faq-section__stat-value">24/7</span>
                <span className="ws-faq-section__stat-label">Platform availability</span>
              </div>
            </div>
          </motion.div>

          <div className="ws-faq-list">
            <div className="ws-faq-list__line" aria-hidden />

            {faqs.map((item, index) => {
              const Icon = faqIcons[index] || HelpCircle;
              const isOpen = open === index;

              return (
                <motion.div
                  key={item.q}
                  className={cn('ws-faq-item', isOpen && 'ws-faq-item--open')}
                  initial={{ opacity: 0, y: 18 }}
                  animate={inView ? { opacity: 1, y: 0 } : {}}
                  transition={{ duration: 0.45, delay: 0.08 + index * 0.07 }}
                >
                  <span className="ws-faq-item__node" aria-hidden>
                    <span className={cn('ws-faq-item__node-dot', isOpen && 'ws-faq-item__node-dot--active')} />
                  </span>

                  <div className="ws-faq-item__panel">
                    <button
                      type="button"
                      className="ws-faq-item__trigger"
                      onClick={() => setOpen(isOpen ? null : index)}
                      aria-expanded={isOpen}
                    >
                      <span className="ws-faq-item__index">{String(index + 1).padStart(2, '0')}</span>

                      <span className="ws-faq-item__icon">
                        <Icon className="h-4 w-4" strokeWidth={1.75} />
                      </span>

                      <span className="ws-faq-item__question">{item.q}</span>

                      <motion.span
                        className="ws-faq-item__chevron"
                        animate={{ rotate: isOpen ? 180 : 0 }}
                        transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
                      >
                        <ChevronDown className="h-5 w-5" strokeWidth={2} />
                      </motion.span>
                    </button>

                    <AnimatePresence initial={false}>
                      {isOpen && (
                        <motion.div
                          className="ws-faq-item__answer-wrap"
                          initial={{ height: 0, opacity: 0 }}
                          animate={{ height: 'auto', opacity: 1 }}
                          exit={{ height: 0, opacity: 0 }}
                          transition={{ duration: 0.34, ease: [0.22, 1, 0.36, 1] }}
                        >
                          <div className="ws-faq-item__answer">
                            <p>{item.a}</p>
                          </div>
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                </motion.div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
