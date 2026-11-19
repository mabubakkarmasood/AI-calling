import { Link } from 'react-router-dom';
import HeroVisual from './HeroVisual';
import HeroRotatingWord from './HeroRotatingWord';

export default function HeroSection() {
  return (
    <section id="hero" className="ws-hero ws-section">
      <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
      <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="ws-hero-grid ws-hero-grid--v5">
          <div className="ws-hero-copy">
            <h1 className="ws-hero-title">
              <span className="ws-hero-title-line">
                The Agentic <HeroRotatingWord />
              </span>
              <span className="ws-hero-title-line">
                platform to drive customer outcomes
              </span>
            </h1>
            <p className="ws-hero-desc">
              Advancall is the complete AI voice and messaging platform for customer-facing teams.
              Deploy AI agents for inbound and outbound calls, WhatsApp commerce, and campaigns — all
              from one enterprise dashboard.
            </p>
            <div className="ws-hero-actions">
              <Link to="/demo" className="ws-btn-primary ws-btn-pill ws-hero-btn">
                Try live demo
              </Link>
              <a href="/register" className="ws-btn-outline ws-btn-pill ws-hero-btn">
                Contact sales
              </a>
            </div>
          </div>

          <HeroVisual />
        </div>
      </div>
    </section>
  );
}
