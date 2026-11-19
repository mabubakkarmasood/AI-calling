import { Link } from 'react-router-dom';
import { ArrowUpRight, Building2, Quote, Users } from 'lucide-react';
import AboutHeroVisual from '../components/AboutHeroVisual';
import {
  aboutCompanyParagraphs,
  aboutCompanyStats,
  aboutCompanyTags,
  parentCompany,
  teamMessage,
} from '../data/aboutContent';
import '../styles/about-page.css';

export default function AboutPageContent() {
  return (
    <article className="ws-about">
      <section className="ws-about-hero ws-hero ws-section">
        <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
        <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-hero-grid ws-hero-grid--v5 ws-about-hero__grid">
            <div className="ws-hero-copy">
              <p className="ws-about-hero__eyebrow">About us</p>
              <h1 className="ws-hero-title">
                Building the future of <span className="ws-gradient-text">agentic conversations</span>
              </h1>
              <p className="ws-hero-desc">
                Advancall helps modern teams deploy AI voice and messaging agents that sound natural,
                integrate deeply, and deliver measurable business outcomes — from first demo to
                enterprise rollout.
              </p>
              <div className="ws-hero-actions">
                <Link to="/register" className="ws-btn-primary ws-btn-pill ws-hero-btn">
                  Sign up
                </Link>
                <Link to="/login" className="ws-btn-outline ws-btn-pill ws-hero-btn">
                  Sign in
                </Link>
              </div>
            </div>
            <AboutHeroVisual />
          </div>
        </div>
      </section>

      <section className="ws-about-company">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-about-company__intro">
            <div className="ws-about-company__copy">
              <p className="ws-about-section__eyebrow">The company</p>
              <h2 className="ws-about-section__title">About Advancall</h2>
              <div className="ws-about-tags">
                {aboutCompanyTags.map((tag) => (
                  <span key={tag} className="ws-about-tags__item">
                    {tag}
                  </span>
                ))}
              </div>
              <div className="ws-about-company__prose">
                {aboutCompanyParagraphs.map((paragraph) => (
                  <p key={paragraph.slice(0, 40)}>{paragraph}</p>
                ))}
              </div>
            </div>
            <div className="ws-about-stats">
              <p className="ws-about-stats__heading">
                <span className="ws-about-stats__heading-dot" aria-hidden />
                Platform at a glance
              </p>
              {aboutCompanyStats.map((stat) => {
                const Icon = stat.icon;
                return (
                  <div key={stat.label} className="ws-about-stats__item">
                    <span className="ws-about-stats__icon" aria-hidden>
                      <Icon className="h-4 w-4" strokeWidth={1.75} />
                    </span>
                    <span className="ws-about-stats__value">{stat.value}</span>
                    <span className="ws-about-stats__label">{stat.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      <section className="ws-about-ceo">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-about-ceo__panel">
            <div className="ws-about-ceo__media">
              <img
                src={teamMessage.photo}
                alt=""
                className="ws-about-ceo__photo"
                loading="lazy"
                decoding="async"
              />
            </div>
            <div className="ws-about-ceo__body">
              <div className="ws-about-ceo__mark" aria-hidden>
                <Quote className="h-8 w-8" strokeWidth={1.5} />
              </div>
              <p className="ws-about-section__eyebrow">Team message</p>
              <blockquote className="ws-about-ceo__quote">{teamMessage.quote}</blockquote>
              <footer className="ws-about-ceo__meta">
                <div className="ws-about-ceo__avatar ws-about-ceo__avatar--team" aria-hidden>
                  <Users className="h-5 w-5" strokeWidth={1.75} />
                </div>
                <div>
                  <cite className="ws-about-ceo__name">{teamMessage.name}</cite>
                  <p className="ws-about-ceo__role">{teamMessage.title}</p>
                </div>
              </footer>
            </div>
          </div>
        </div>
      </section>

      <section className="ws-about-parent">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-about-parent__card">
            <div className="ws-about-parent__icon" aria-hidden>
              <Building2 className="h-7 w-7" strokeWidth={1.75} />
            </div>
            <div className="ws-about-parent__content">
              <p className="ws-about-section__eyebrow">{parentCompany.tagline}</p>
              <h2 className="ws-about-section__title">{parentCompany.name}</h2>
              <p className="ws-about-parent__desc">{parentCompany.description}</p>
              <ul className="ws-about-parent__list">
                {parentCompany.highlights.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
              <a
                href={parentCompany.websiteUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="ws-about-parent__link"
              >
                {parentCompany.websiteLabel}
                <ArrowUpRight className="h-4 w-4" aria-hidden />
              </a>
            </div>
          </div>
        </div>
      </section>

      <section className="ws-about-bottom">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-about-bottom__inner">
            <p className="ws-about-bottom__text">Ready to see Advancall on your stack?</p>
            <div className="ws-about-bottom__actions">
              <Link to="/login" className="ws-about-page__btn ws-about-page__btn--ghost">
                Sign in
              </Link>
              <Link to="/register" className="ws-about-page__btn ws-about-page__btn--primary">
                Sign up
              </Link>
            </div>
          </div>
        </div>
      </section>
    </article>
  );
}
