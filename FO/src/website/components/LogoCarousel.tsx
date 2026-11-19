import { companyLogos, type CompanyLogo } from '../data/homeContent';

function TrustMarqueeRow({ logos }: { logos: CompanyLogo[] }) {
  const doubled = [...logos, ...logos];

  return (
    <div className="ws-trust-bar__inner">
      <div className="ws-logo-carousel-fade ws-logo-carousel-fade--left pointer-events-none absolute inset-y-0 left-0 z-10" />
      <div className="ws-logo-carousel-fade ws-logo-carousel-fade--right pointer-events-none absolute inset-y-0 right-0 z-10" />
      <div className="ws-marquee-track flex w-max gap-12">
        {doubled.map((logo, i) => (
          <div key={`${logo.name}-${i}`} className="ws-trust-bar__logo">
            <img src={logo.src} alt={logo.name} className="ws-trust-bar__logo-img" loading="lazy" />
          </div>
        ))}
      </div>
    </div>
  );
}

export default function LogoCarousel() {
  return (
    <section className="ws-trust-bar">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <h1 className="ws-trust-bar__heading">
          Leading Companies Worldwide Choose{' '}
          <span className="ws-gradient-text">The Advantech </span>
        </h1>
      </div>
      <div className="ws-trust-bar__marquees">
        <TrustMarqueeRow logos={companyLogos} />
      </div>
    </section>
  );
}
