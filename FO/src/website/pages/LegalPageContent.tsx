import { Link } from 'react-router-dom';
import type { LegalPageMeta } from '../data/legalTypes';
import '../styles/legal-page.css';

type LegalPageContentProps = {
  meta: LegalPageMeta;
};

export default function LegalPageContent({ meta }: LegalPageContentProps) {
  return (
    <article className="ws-legal">
      <section className="ws-legal-hero ws-hero ws-section">
        <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
        <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-legal-hero__inner">
            <p className="ws-legal-hero__eyebrow">{meta.eyebrow}</p>
            <h1 className="ws-hero-title">{meta.title}</h1>
            <p className="ws-hero-desc ws-legal-hero__desc">{meta.description}</p>
            <p className="ws-legal-hero__updated">Last updated: {meta.lastUpdated}</p>
            <div className="ws-legal-hero__links">
              <Link to="/privacy" className={meta.title === 'Privacy Policy' ? 'is-active' : undefined}>
                Privacy Policy
              </Link>
              <span aria-hidden>·</span>
              <Link to="/terms" className={meta.title === 'Terms of Service' ? 'is-active' : undefined}>
                Terms of Service
              </Link>
            </div>
          </div>
        </div>
      </section>

      <section className="ws-legal-body">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-legal-layout">
            <nav className="ws-legal-toc" aria-label="On this page">
              <p className="ws-legal-toc__label">On this page</p>
              <ol>
                {meta.sections.map((section) => (
                  <li key={section.id}>
                    <a href={`#${section.id}`}>{section.title.replace(/^\d+\.\s*/, '')}</a>
                  </li>
                ))}
              </ol>
            </nav>

            <div className="ws-legal-prose">
              {meta.sections.map((section) => (
                <section key={section.id} id={section.id} className="ws-legal-section">
                  <h2>{section.title}</h2>
                  {section.paragraphs.map((paragraph) => (
                    <p key={paragraph.slice(0, 48)}>{paragraph}</p>
                  ))}
                  {section.bullets && section.bullets.length > 0 && (
                    <ul>
                      {section.bullets.map((item) => (
                        <li key={item.slice(0, 48)}>{item}</li>
                      ))}
                    </ul>
                  )}
                </section>
              ))}

              <div className="ws-legal-cta">
                <p>Questions about {meta.title === 'Privacy Policy' ? 'privacy' : 'these terms'}?</p>
                <Link to="/contact" className="ws-btn-primary ws-btn-pill">
                  Contact us
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>
    </article>
  );
}
