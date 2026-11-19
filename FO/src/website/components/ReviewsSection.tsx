import { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useInView } from 'framer-motion';
import { ChevronLeft, ChevronRight, Quote, Star } from 'lucide-react';
import { cn } from '../../lib/utils';
import { reviews } from '../data/homeContent';

const AUTOPLAY_MS = 5200;

const stats = [
  { value: '4.9/5', label: 'Average client rating' },
  { value: '120+', label: 'Teams onboarded' },
  { value: '99.9%', label: 'Platform uptime' },
];

export default function ReviewsSection() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const sectionRef = useRef<HTMLElement>(null);
  const inView = useInView(sectionRef, { once: true, margin: '-80px' });

  const goTo = useCallback((index: number) => {
    const total = reviews.length;
    setActive(((index % total) + total) % total);
  }, []);

  const prev = useCallback(() => goTo(active - 1), [active, goTo]);
  const next = useCallback(() => goTo(active + 1), [active, goTo]);

  useEffect(() => {
    if (paused) return undefined;
    const timer = window.setInterval(() => goTo(active + 1), AUTOPLAY_MS);
    return () => window.clearInterval(timer);
  }, [active, goTo, paused]);

  const current = reviews[active];
  const prevReview = reviews[(active - 1 + reviews.length) % reviews.length];
  const nextReview = reviews[(active + 1) % reviews.length];

  return (
    <section
      ref={sectionRef}
      id="reviews"
      className="ws-reviews-section ws-section ws-home-section-pad px-4 sm:px-6"
    >
      <div className="ws-reviews-section__glow" aria-hidden />

      <div className="relative mx-auto max-w-7xl">
        <motion.div
          className="mb-12 text-center lg:mb-14"
          initial={{ opacity: 0, y: 24 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.5 }}
        >
          <h2 className="text-3xl font-bold sm:text-4xl">
            Loved by <span className="ws-gradient-text">current clients</span>
          </h2>
          <p className="ws-text-muted mx-auto mt-4 max-w-2xl text-lg">
            Teams worldwide trust Advancall for revenue-critical conversations.
          </p>
        </motion.div>

        <motion.div
          className="ws-reviews-stats"
          initial={{ opacity: 0, y: 20 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.5, delay: 0.08 }}
        >
          {stats.map((stat) => (
            <div key={stat.label} className="ws-reviews-stat">
              <p className="ws-reviews-stat__value">{stat.value}</p>
              <p className="ws-reviews-stat__label">{stat.label}</p>
            </div>
          ))}
        </motion.div>

        <div
          className="ws-reviews-stage"
          onMouseEnter={() => setPaused(true)}
          onMouseLeave={() => setPaused(false)}
        >
          <article className="ws-reviews-ghost ws-reviews-ghost--left" aria-hidden>
            <p className="line-clamp-4 text-sm leading-relaxed opacity-70">&ldquo;{prevReview.quote}&rdquo;</p>
            <p className="mt-4 text-xs font-semibold">{prevReview.name}</p>
          </article>

          <article className="ws-reviews-ghost ws-reviews-ghost--right" aria-hidden>
            <p className="line-clamp-4 text-sm leading-relaxed opacity-70">&ldquo;{nextReview.quote}&rdquo;</p>
            <p className="mt-4 text-xs font-semibold">{nextReview.name}</p>
          </article>

          <button
            type="button"
            className="ws-reviews-arrow ws-reviews-arrow--left"
            onClick={prev}
            aria-label="Previous review"
          >
            <ChevronLeft className="h-5 w-5" strokeWidth={2} />
          </button>

          <div className="ws-reviews-spotlight">
            <Quote className="ws-reviews-spotlight__mark" aria-hidden />

            <AnimatePresence mode="wait">
              <motion.div
                key={current.name}
                className="ws-reviews-spotlight__content"
                initial={{ opacity: 0, y: 18, filter: 'blur(6px)' }}
                animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
                exit={{ opacity: 0, y: -14, filter: 'blur(6px)' }}
                transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
              >
                <div className="mb-5 flex gap-1">
                  {Array.from({ length: current.rating }).map((_, i) => (
                    <Star key={i} className="h-4 w-4 fill-[var(--ws-accent)] text-[var(--ws-accent)]" />
                  ))}
                </div>

                <p className="text-xl leading-relaxed sm:text-2xl sm:leading-relaxed">
                  &ldquo;{current.quote}&rdquo;
                </p>

                <div className="mt-8 flex items-center gap-4">
                  <div className="ws-reviews-spotlight__avatar">{current.name.charAt(0)}</div>
                  <div>
                    <p className="text-lg font-semibold">{current.name}</p>
                    <p className="ws-text-muted text-sm">{current.role}</p>
                  </div>
                </div>
              </motion.div>
            </AnimatePresence>
          </div>

          <button
            type="button"
            className="ws-reviews-arrow ws-reviews-arrow--right"
            onClick={next}
            aria-label="Next review"
          >
            <ChevronRight className="h-5 w-5" strokeWidth={2} />
          </button>
        </div>

        <motion.div
          className="ws-reviews-pickers"
          initial={{ opacity: 0, y: 16 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.5, delay: 0.18 }}
        >
          {reviews.map((review, index) => (
            <button
              key={review.name}
              type="button"
              className={cn(
                'ws-reviews-picker',
                index === active && 'ws-reviews-picker--active',
              )}
              onClick={() => goTo(index)}
              aria-label={`Show review from ${review.name}`}
              aria-pressed={index === active}
            >
              <span className="ws-reviews-picker__avatar">{review.name.charAt(0)}</span>
              <span className="ws-reviews-picker__meta">
                <span className="ws-reviews-picker__name">{review.name}</span>
                <span className="ws-reviews-picker__role">{review.role}</span>
              </span>
            </button>
          ))}
        </motion.div>
      </div>
    </section>
  );
}
