const INTEGRATIONS_HERO_IMAGE = '/website/integrations/integrations-hero.png';

export default function IntegrationsHeroVisual() {
  return (
    <div className="ws-integrations-hero-visual" aria-hidden>
      <img
        src={INTEGRATIONS_HERO_IMAGE}
        alt=""
        className="ws-integrations-hero-visual__img"
        loading="eager"
        decoding="async"
      />
    </div>
  );
}
