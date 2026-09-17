import { companyLogos } from '../data/homeContent';

export default function LogoCarousel() {
  const doubled = [...companyLogos, ...companyLogos];

  return (
    <section className="ws-logo-carousel border-y border-white/10 py-10">
      <p className="ws-text-muted mb-8 text-center text-sm font-medium uppercase tracking-widest">
        Trusted by innovative teams
      </p>
      <div className="relative overflow-hidden">
        <div className="ws-logo-carousel-fade ws-logo-carousel-fade--left pointer-events-none absolute inset-y-0 left-0 z-10 w-24" />
        <div className="ws-logo-carousel-fade ws-logo-carousel-fade--right pointer-events-none absolute inset-y-0 right-0 z-10 w-24" />
        <div className="ws-marquee-track flex w-max gap-12 px-6">
          {doubled.map((name, i) => (
            <div
              key={`${name}-${i}`}
              className="ws-logo-carousel-item flex h-14 min-w-[140px] shrink-0 items-center justify-center rounded-xl px-6 text-sm font-semibold tracking-wide"
            >
              {name}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
