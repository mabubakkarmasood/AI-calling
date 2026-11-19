import { Link } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, KeyRound, ShieldCheck } from 'lucide-react';
import { contactNavHref } from '../data/homeContent';
import IntegrationsHeroVisual from '../components/IntegrationsHeroVisual';
import {
  appIntegrationsHref,
  integrationsNavHref,
  websiteIntegrations,
} from '../data/integrationsContent';
import '../styles/integrations-page.css';

export default function IntegrationsPageContent() {
  const homeHref = '/';
  const contactHref = contactNavHref.main;
  const integrationsBase = integrationsNavHref.main;

  return (
    <article className="ws-integrations-page">
      <section className="ws-integrations-page__hero ws-hero ws-section">
        <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
        <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
        <div className="ws-integrations-page__container">
          <div className="ws-hero-grid ws-hero-grid--v5 ws-integrations-page__hero-grid">
            <div className="ws-hero-copy">
              <Link to={homeHref} className="ws-integrations-page__back">
                <ArrowLeft className="h-4 w-4" aria-hidden />
                Back to home
              </Link>
              <p className="ws-integrations-page__eyebrow">Integrations</p>
              <h1 className="ws-hero-title">
                Connect your stack to <span className="ws-gradient-text">Advancall</span>
              </h1>
              <p className="ws-hero-desc">
                Step-by-step guides for every native integration — what syncs, what you need before you
                start, and how to connect from your Advancall workspace (no code required).
              </p>
              <div className="ws-hero-actions">
                <Link to="/login" className="ws-btn-primary ws-btn-pill ws-hero-btn">
                  Sign in to connect
                </Link>
                <Link to="/register" className="ws-btn-outline ws-btn-pill ws-hero-btn">
                  Create account
                </Link>
              </div>
            </div>
            <IntegrationsHeroVisual />
          </div>
        </div>
      </section>

      <section className="ws-integrations-page__catalog ws-section">
        <div className="ws-integrations-page__container">
          <div className="ws-integrations-page__catalog-intro">
            <p className="ws-integrations-page__eyebrow">Catalog</p>
            <h2 className="ws-integrations-page__section-title">All native integrations</h2>
            <p className="ws-integrations-page__section-lead">
              Choose an integration below to jump to its setup guide. After connecting, manage everything
              from <strong>Integrations</strong> in your logged-in workspace.
            </p>
          </div>

          <div className="ws-native-integration-grid ws-integrations-page__grid">
            {websiteIntegrations.map((item) => (
              <a
                key={item.slug}
                href={`#${item.slug}`}
                className="ws-native-integration-card ws-integrations-page__grid-link"
                style={{ '--int-color': item.color } as React.CSSProperties}
              >
                <span className="ws-native-integration-card__logo">
                  <img src={item.logo} alt="" />
                </span>
                <div>
                  <strong>{item.name}</strong>
                  <small>{item.desc}</small>
                </div>
              </a>
            ))}
          </div>
        </div>
      </section>

      <section className="ws-integrations-page__guides ws-section">
        <div className="ws-integrations-page__container">
          {websiteIntegrations.map((item, index) => (
            <article
              key={item.slug}
              id={item.slug}
              className={`ws-integrations-guide${index % 2 === 1 ? ' ws-integrations-guide--alt' : ''}`}
            >
              <div className="ws-integrations-guide__head">
                <div className="ws-integrations-guide__copy">
                  <p className="ws-integrations-guide__category">{item.category}</p>
                  <h2 className="ws-integrations-guide__title">{item.name}</h2>
                  <p className="ws-integrations-guide__summary">{item.summary}</p>
                  <p className="ws-integrations-guide__auth">
                    {item.authType === 'oauth' ? (
                      <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden />
                    ) : (
                      <KeyRound className="h-4 w-4 shrink-0" aria-hidden />
                    )}
                    {item.authLabel}
                  </p>
                </div>
                <span
                  className="ws-integrations-guide__logo"
                  style={{ '--int-color': item.color } as React.CSSProperties}
                  aria-hidden
                >
                  <img src={item.logo} alt="" />
                </span>
              </div>

              <div className="ws-integrations-guide__columns">
                <div className="ws-integrations-guide__panel">
                  <h3>What syncs</h3>
                  <ul>
                    {item.syncs.map((line) => (
                      <li key={line}>
                        <CheckCircle2 className="h-4 w-4 shrink-0" strokeWidth={2} aria-hidden />
                        <span>{line}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="ws-integrations-guide__panel">
                  <h3>Before you start</h3>
                  <ul>
                    {item.prerequisites.map((line) => (
                      <li key={line}>
                        <span className="ws-integrations-guide__bullet" aria-hidden />
                        <span>{line}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="ws-integrations-guide__steps">
                <h3>How to connect</h3>
                <ol>
                  {item.steps.map((step, stepIndex) => (
                    <li key={step.title}>
                      <span className="ws-integrations-guide__step-num">{stepIndex + 1}</span>
                      <div>
                        <strong>{step.title}</strong>
                        <p>{step.body}</p>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>

              <div className="ws-integrations-guide__actions">
                <Link
                  to={appIntegrationsHref}
                  className="ws-btn-primary ws-btn-pill ws-hero-btn ws-integrations-guide__btn"
                >
                  Open Integrations in app
                </Link>
                <Link
                  to={contactHref}
                  className="ws-btn-outline ws-btn-pill ws-hero-btn ws-integrations-guide__btn"
                >
                  Need help? Contact us
                </Link>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="ws-integrations-page__footer-cta ws-section">
        <div className="ws-integrations-page__container ws-integrations-page__footer-cta-inner">
          <h2 className="text-2xl font-bold sm:text-3xl">Ready to connect?</h2>
          <p className="ws-text-muted mt-3 text-lg">
            Sign in, open Integrations, and follow the guides above. Enterprise teams can{' '}
            <Link to={contactHref} className="ws-integrations-page__inline-link">
              talk to us
            </Link>{' '}
            for custom CRM or API workflows.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Link to="/register" className="ws-btn-primary ws-btn-pill ws-hero-btn">
              Get started
            </Link>
            <a
              href={`${integrationsBase}#hubspot`}
              className="ws-btn-outline ws-btn-pill ws-hero-btn"
            >
              Jump to first guide
            </a>
          </div>
        </div>
      </section>
    </article>
  );
}
