import { useRef, useState, type ReactNode } from 'react';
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
import { faqs as homeFaqs } from '../data/homeContent';
import type { FaqItem } from '../data/featureFaqs';

type FaqSectionProps = {
  id?: string;
  items?: FaqItem[];
  eyebrow?: string;
  title?: ReactNode;
  lead?: string;
  className?: string;
};

const faqIcons: LucideIcon[] = [Sparkles, HelpCircle, Gift, MessageCircle, ShieldCheck];

export default function FaqSection({
  id = 'faq',
  items = homeFaqs,
  eyebrow = 'Support',
  title = (
    <>
      Frequently asked <span className="ws-gradient-text">questions</span>
    </>
  ),
  lead = 'Quick answers about setup, channels, security, and getting started with Advancall.',
  className,
}: FaqSectionProps) {
  const [open, setOpen] = useState<number | null>(0);
  const sectionRef = useRef<HTMLElement>(null);
  const inView = useInView(sectionRef, { once: true, margin: '-80px' });

  return (
    <section
      id={id}
      ref={sectionRef}
      className={cn('ws-faq-section ws-section ws-home-section-pad px-4 sm:px-6', className)}
    >
      <div className="ws-faq-section__glow" aria-hidden />

      <div className="relative mx-auto max-w-6xl">
        <div className="grid gap-12 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:items-start lg:gap-16">
          <div className="ws-faq-section__intro lg:sticky lg:top-28">
            <p className="ws-faq-section__eyebrow">{eyebrow}</p>
            <h2 className="ws-faq-section__title text-3xl font-bold sm:text-4xl">{title}</h2>
            <p className="ws-faq-section__lead mt-4 max-w-md text-lg leading-relaxed">{lead}</p>

            <div className="ws-faq-section__stats">
              <div className="ws-faq-section__stat">
                <span className="ws-faq-section__stat-value">{items.length}</span>
                <span className="ws-faq-section__stat-label">Core topics covered</span>
              </div>
              <div className="ws-faq-section__stat">
                <span className="ws-faq-section__stat-value">24/7</span>
                <span className="ws-faq-section__stat-label">Platform availability</span>
              </div>
            </div>
          </div>

          <div className="ws-faq-list">
            <div className="ws-faq-list__line" aria-hidden />

            {items.map((item, index) => {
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
