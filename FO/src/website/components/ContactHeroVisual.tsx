const CONTACT_HERO_PHOTO =
  'https://images.unsplash.com/photo-1556761175-b413da4baf72?w=960&h=720&fit=crop&q=80';

export default function ContactHeroVisual() {
  return (
    <div className="ws-about-hero-visual ws-contact-hero-visual" aria-hidden>
      <div className="ws-about-hero-visual__frame">
        <img
          src={CONTACT_HERO_PHOTO}
          alt=""
          className="ws-about-hero-visual__photo"
          loading="eager"
          decoding="async"
        />
      </div>
    </div>
  );
}
