const TEAM_PHOTO =
  'https://images.unsplash.com/photo-1600880292203-757bb62b4baf?w=960&h=720&fit=crop&q=80';

export default function AboutHeroVisual() {
  return (
    <div className="ws-about-hero-visual" aria-hidden>
      <div className="ws-about-hero-visual__frame">
        <img
          src={TEAM_PHOTO}
          alt=""
          className="ws-about-hero-visual__photo"
          loading="eager"
          decoding="async"
        />
        <div className="ws-about-hero-visual__float ws-about-hero-visual__float--channels">
          <span className="ws-about-hero-visual__float-label">Channels</span>
          <strong>Voice · WhatsApp · Chat</strong>
        </div>
        <div className="ws-about-hero-visual__float ws-about-hero-visual__float--agents">
          <span className="ws-about-hero-visual__float-label">AI agents</span>
          <strong>8 specialist roles</strong>
        </div>
        <div className="ws-about-hero-visual__avatars">
          <span />
          <span />
          <span />
          <span className="ws-about-hero-visual__avatars-more">+</span>
        </div>
      </div>
    </div>
  );
}
