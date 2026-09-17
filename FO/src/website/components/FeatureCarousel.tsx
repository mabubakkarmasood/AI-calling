import { useCallback, useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import {
  ArrowUpRight,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Database,
  Headphones,
  Megaphone,
  MessageCircle,
  Phone,
  Plug,
  Shield,
  Sparkles,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { features } from '../data/homeContent';

const iconMap = {
  phone: Phone,
  headphones: Headphones,
  message: MessageCircle,
  megaphone: Megaphone,
  database: Database,
  plug: Plug,
  chart: BarChart3,
  shield: Shield,
} as const;

const AUTOPLAY_MS = 4500;
const CARD_GAP = 20;
const CAROUSEL_BG_SRC = '/agent-robo/feature-carousel-bg.png';

export default function FeatureCarousel() {
  const viewportRef = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const [offsetX, setOffsetX] = useState(0);
  const [layout, setLayout] = useState({ cardW: 0, viewportW: 0, bgShiftY: 0 });

  const goTo = useCallback((index: number) => {
    const total = features.length;
    setActive(((index % total) + total) % total);
  }, []);

  const prev = useCallback(() => goTo(active - 1), [active, goTo]);
  const next = useCallback(() => goTo(active + 1), [active, goTo]);

  const getBgShiftX = useCallback(
    (index: number) => {
      if (!layout.cardW || !layout.viewportW) return 0;
      const cardCenter = offsetX + index * (layout.cardW + CARD_GAP) + layout.cardW / 2;
      return layout.viewportW / 2 - cardCenter;
    },
    [layout.cardW, layout.viewportW, offsetX],
  );

  const updateLayout = useCallback(() => {
    const viewport = viewportRef.current;
    if (!viewport) return;
    const card = viewport.querySelector('.ws-feature-carousel-card') as HTMLElement | null;
    if (!card) return;

    const cardW = card.offsetWidth;
    const viewportW = viewport.offsetWidth;
    const center = viewportW / 2 - cardW / 2 - active * (cardW + CARD_GAP);

    const viewportRect = viewport.getBoundingClientRect();
    const cardRect = card.getBoundingClientRect();
    const cardCenterY = cardRect.top + cardRect.height / 2 - viewportRect.top;
    const viewportCenterY = viewportRect.height / 2;
    const bgShiftY = viewportCenterY - cardCenterY;

    setOffsetX(center);
    setLayout({ cardW, viewportW, bgShiftY });
  }, [active]);

  useEffect(() => {
    updateLayout();
    window.addEventListener('resize', updateLayout);
    return () => window.removeEventListener('resize', updateLayout);
  }, [updateLayout]);

  useEffect(() => {
    if (paused) return undefined;
    const timer = window.setInterval(() => {
      setActive((i) => (i + 1) % features.length);
    }, AUTOPLAY_MS);
    return () => window.clearInterval(timer);
  }, [paused]);

  return (
    <div
      className="ws-feature-carousel"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
    >
      <div ref={viewportRef} className="ws-feature-carousel-viewport">
        <button
          type="button"
          className="ws-feature-carousel-arrow ws-feature-carousel-arrow--left"
          onClick={prev}
          aria-label="Previous feature"
        >
          <ChevronLeft className="h-5 w-5" strokeWidth={2} />
        </button>
        <button
          type="button"
          className="ws-feature-carousel-arrow ws-feature-carousel-arrow--right"
          onClick={next}
          aria-label="Next feature"
        >
          <ChevronRight className="h-5 w-5" strokeWidth={2} />
        </button>

        <div className="ws-feature-carousel-bg" aria-hidden>
          <img src={CAROUSEL_BG_SRC} alt="" draggable={false} />
        </div>

        <div className="ws-feature-carousel-fade ws-feature-carousel-fade--left" aria-hidden />
        <div className="ws-feature-carousel-fade ws-feature-carousel-fade--right" aria-hidden />

        <div className="ws-feature-carousel-mask">
          <motion.div
            className="ws-feature-carousel-track"
            animate={{ x: offsetX }}
            transition={{ type: 'spring', stiffness: 260, damping: 32 }}
          >
            {features.map((feature, index) => {
              const Icon = iconMap[feature.icon as keyof typeof iconMap] || Phone;
              const isActive = index === active;
              const distance = Math.abs(index - active);
              const bgShiftX = getBgShiftX(index);

              return (
                <motion.article
                  key={feature.id}
                  className={cn(
                    'ws-feature-carousel-card',
                    isActive && 'ws-feature-carousel-card--active',
                  )}
                  onClick={() => goTo(index)}
                  animate={{
                    scale: isActive ? 1 : distance === 1 ? 0.92 : 0.86,
                    opacity: isActive ? 1 : distance === 1 ? 0.72 : 0.45,
                  }}
                  transition={{ type: 'spring', stiffness: 280, damping: 28 }}
                >
                  <div className="ws-feature-carousel-card__glass" aria-hidden>
                    <img
                      className="ws-feature-carousel-card__bg-blur"
                      src={CAROUSEL_BG_SRC}
                      alt=""
                      draggable={false}
                      style={{
                        transform: `translate(calc(-50% + ${bgShiftX}px), calc(-50% + ${layout.bgShiftY}px))`,
                      }}
                    />
                    <div className="ws-feature-carousel-card__glass-tint" />
                  </div>

                  <div className="ws-feature-carousel-card__content">
                    <div className="ws-feature-carousel-card__top">
                      <Sparkles className="h-4 w-4 opacity-60" strokeWidth={1.5} />
                      <span className="text-xs font-medium uppercase tracking-wider text-white/70">
                        {feature.category}
                      </span>
                      <ArrowUpRight className="h-4 w-4 opacity-60" strokeWidth={1.5} />
                    </div>

                    <div className="ws-feature-carousel-card__visual">
                      <div className="ws-feature-carousel-card__icon-ring">
                        <Icon className="h-14 w-14 text-white/90 sm:h-16 sm:w-16" strokeWidth={1.25} />
                      </div>
                    </div>

                    <div className="ws-feature-carousel-card__body">
                      <p className="text-xs font-medium uppercase tracking-wider text-white/50">
                        {feature.category}
                      </p>
                      <h3 className="mt-1 text-lg font-semibold leading-snug text-white">{feature.title}</h3>
                      <p className="ws-text-muted mt-2 line-clamp-3 text-sm leading-relaxed">{feature.desc}</p>
                    </div>

                    <div className="ws-feature-carousel-card__footer">
                      <div>
                        <p className="text-[10px] font-medium uppercase tracking-wider text-white/45">Included</p>
                        <p className="text-sm font-semibold text-white">{feature.highlight}</p>
                      </div>
                      <a
                        href="/register"
                        className="ws-feature-carousel-card__cta"
                        aria-label={`Try ${feature.title}`}
                        onClick={(e) => e.stopPropagation()}
                      >
                        <ArrowUpRight className="h-4 w-4" />
                      </a>
                    </div>
                  </div>
                </motion.article>
              );
            })}
          </motion.div>
        </div>
      </div>
    </div>
  );
}
