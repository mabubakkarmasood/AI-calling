import { ArrowRight, BarChart3, Globe2, Megaphone, MessageCircle } from 'lucide-react';
import { heroHighlights } from '../data/homeContent';

const iconMap = {
  globe: Globe2,
  message: MessageCircle,
  megaphone: Megaphone,
  chart: BarChart3,
};

export default function HeroFeatureStrip() {
  return (
    <div className="mt-8 grid gap-4 sm:mt-10 sm:grid-cols-2 xl:grid-cols-4">
      {heroHighlights.map((item) => {
        const Icon = iconMap[item.icon as keyof typeof iconMap] || Globe2;
        return (
          <a
            key={item.id}
            href="#features"
            className="ws-hero-card group relative flex min-h-[120px] flex-col justify-between rounded-2xl p-5 transition-transform duration-300 hover:-translate-y-0.5"
          >
            <ArrowRight className="absolute right-4 top-4 h-4 w-4 text-slate-400 transition-all group-hover:translate-x-0.5 group-hover:text-slate-600" />
            <div className="ws-hero-card__icon mb-4 flex h-10 w-10 items-center justify-center rounded-xl">
              <Icon className="h-5 w-5 text-[var(--ws-accent)]" strokeWidth={1.5} />
            </div>
            <div>
              <p className="text-base font-semibold text-slate-900">{item.title}</p>
              <p className="mt-1 text-sm leading-snug text-slate-500">{item.subtitle}</p>
            </div>
          </a>
        );
      })}
    </div>
  );
}
