import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle2 } from 'lucide-react';
import FaqSection from '../components/FaqSection';
import FeatureHeroVisual from '../components/FeatureHeroVisual';
import { getFeatureFaqs } from '../data/featureFaqs';
import WebsiteLayout from '../WebsiteLayout';
import { getFeatureHeroImage, isFeatureHeroIllustration } from '../data/featureHeroImages';
import { getPlatformFeatureBySlug } from '../data/platformFeatures';
import '../styles/about-page.css';
import '../styles/feature-page.css';

export default function FeatureDetailPage() {
  const { slug } = useParams<{ slug: string }>();
  const feature = getPlatformFeatureBySlug(slug);
  const homeHref = '/';
  const featuresHref = `${homeHref}#platform-features`;

  const body = !feature ? (
    <div className="ws-feature-page ws-feature-page--missing">
      <div className="mx-auto max-w-3xl px-4 py-20 text-center sm:px-6">
        <h1 className="text-2xl font-bold text-slate-900">Feature not found</h1>
        <p className="mt-3 text-slate-600">This feature page does not exist or was moved.</p>
        <Link to={homeHref} className="ws-feature-page__back ws-feature-page__back--inline mt-8">
          Back to home
        </Link>
      </div>
    </div>
  ) : (
    <article className="ws-feature-page">
      <section className="ws-feature-page__hero ws-hero ws-section">
        <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
        <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <Link to={featuresHref} className="ws-feature-page__back">
            <ArrowLeft className="h-4 w-4" aria-hidden />
            All platform features
          </Link>
          <div className="ws-hero-grid ws-hero-grid--v5 ws-feature-page__hero-grid">
            <div className="ws-hero-copy">
              <p className="ws-feature-page__eyebrow">Advancall platform</p>
              <h1 className="ws-hero-title ws-feature-page__title">{feature.title}</h1>
              <p className="ws-hero-desc ws-feature-page__tagline">{feature.tagline}</p>
              {feature.heroPoints?.length ? (
                <ul className="ws-feature-page__hero-points">
                  {feature.heroPoints.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              ) : null}
              <div className="ws-hero-actions">
                <Link to="/register" className="ws-btn-primary ws-btn-pill ws-hero-btn">
                  Get started
                </Link>
                <Link to="/demo" className="ws-btn-outline ws-btn-pill ws-hero-btn">
                  View live demo
                </Link>
              </div>
            </div>
            <FeatureHeroVisual
              title={feature.title}
              tagline={feature.tagline}
              icon={feature.icon}
              accentColor={feature.accentColor}
              imageUrl={getFeatureHeroImage(feature.slug)}
              illustration={isFeatureHeroIllustration(feature.slug)}
            />
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-4 pb-16 pt-10 sm:px-6 lg:pb-20">
        <section className="ws-feature-page__section">
          <h2 className="ws-feature-page__section-title">Overview</h2>
          <p className="ws-feature-page__prose">{feature.overview}</p>
        </section>

        <div className="ws-feature-page__columns">
          <section className="ws-feature-page__section ws-feature-page__panel">
            <h2 className="ws-feature-page__section-title">Key capabilities</h2>
            <ul className="ws-feature-page__list">
              {feature.highlights.map((item) => (
                <li key={item}>
                  <CheckCircle2 className="ws-feature-page__check" aria-hidden />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </section>

          <section className="ws-feature-page__section ws-feature-page__panel">
            <h2 className="ws-feature-page__section-title">Common use cases</h2>
            <ul className="ws-feature-page__use-cases">
              {feature.useCases.map((item) => (
                <li key={item.title}>
                  <strong>{item.title}</strong>
                  <p>{item.body}</p>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <section className="ws-feature-page__section ws-feature-page__panel">
          <h2 className="ws-feature-page__section-title">Included in the platform</h2>
          <ul className="ws-feature-page__includes">
            {feature.includes.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      </div>

      {getFeatureFaqs(feature.slug).length > 0 ? (
        <FaqSection
          id="feature-faq"
          items={getFeatureFaqs(feature.slug)}
          eyebrow={`${feature.title} FAQ`}
          title={
            <>
              Questions about <span className="ws-gradient-text">{feature.title}</span>
            </>
          }
          lead={`Common questions about ${feature.title} — setup, day-to-day use, and how it fits your Advancall workspace.`}
          className="ws-feature-page__faq"
        />
      ) : null}

      <div className="mx-auto max-w-7xl px-4 pb-16 sm:px-6 lg:pb-20">
        <div className="ws-feature-page__cta">
          <div>
            <h2 className="ws-feature-page__cta-title">Ready to use {feature.title}?</h2>
            <p className="ws-feature-page__cta-sub">
              Start a trial or talk to our team about rolling this out on your stack.
            </p>
          </div>
          <div className="ws-feature-page__cta-actions">
            <Link to="/register" className="ws-feature-page__btn ws-feature-page__btn--primary">
              Get started
            </Link>
            <Link to="/demo" className="ws-feature-page__btn ws-feature-page__btn--outline">
              View live demo
            </Link>
          </div>
        </div>
      </div>
    </article>
  );

  return <WebsiteLayout>{body}</WebsiteLayout>;
}
