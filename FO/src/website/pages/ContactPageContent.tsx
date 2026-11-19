import { FormEvent, useEffect, useState } from 'react';
import ContactHeroVisual from '../components/ContactHeroVisual';
import { contactChannels, contactMapEmbedUrl, contactOffices } from '../data/contactContent';
import { headerPhone } from '../data/homeContent';
import { submitWebsiteContact, type ContactTopic } from '../lib/contactApi';
import '../styles/about-page.css';
import '../styles/contact-page.css';

export default function ContactPageContent() {
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sent) return;
    const timer = window.setTimeout(() => setSent(false), 3000);
    return () => window.clearTimeout(timer);
  }, [sent]);

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    const form = event.currentTarget;
    const data = new FormData(form);
    const topic = String(data.get('topic') || 'sales') as ContactTopic;
    setSubmitting(true);
    try {
      await submitWebsiteContact({
        name: String(data.get('name') || '').trim(),
        email: String(data.get('email') || '').trim(),
        company: String(data.get('company') || '').trim() || undefined,
        topic,
        message: String(data.get('message') || '').trim(),
      });
      setSent(true);
      form.reset();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not send your message.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <article className="ws-contact">
      <section className="ws-contact-hero ws-hero ws-section">
        <div className="ws-hero-bg ws-hero-bg-a" aria-hidden />
        <div className="ws-hero-bg ws-hero-bg-b" aria-hidden />
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="ws-hero-grid ws-hero-grid--v5 ws-contact-hero__grid">
            <div className="ws-hero-copy">
              <p className="ws-contact-hero__eyebrow">Contact us</p>
              <h1 className="ws-hero-title">
                Let&apos;s talk about your <span className="ws-gradient-text">voice & messaging</span>{' '}
                goals
              </h1>
              <p className="ws-hero-desc">
                Reach our team for demos, enterprise plans, or support. We typically respond within one
                business day.
              </p>
              <div className="ws-hero-actions">
                <a
                  href={`tel:${headerPhone.replace(/\D/g, '')}`}
                  className="ws-btn-primary ws-btn-pill ws-hero-btn"
                >
                  <span>
                    Talk to an expert:{' '}
                    <strong>{headerPhone}</strong>
                  </span>
                </a>
              </div>
            </div>

            <div className="ws-contact-hero__media">
              <ContactHeroVisual />
              <div className="ws-contact-panel ws-contact-hero__form-on-image" id="contact-form">
                <h2 className="ws-contact-panel__title">Send a message</h2>
                {!sent ? (
                  <p className="ws-contact-panel__lead ws-contact-hero__form-lead">
                    Share a bit about your use case — outbound sales, support, WhatsApp commerce, or
                    enterprise rollout.
                  </p>
                ) : null}
                {sent ? (
                  <div
                    className="ws-contact-form-success flex flex-col items-center justify-center py-10 text-center min-h-[14rem]"
                    role="status"
                    aria-live="polite"
                  >
                    <p className="text-lg font-semibold text-green-700 dark:text-green-300">
                      Your message is submitted.
                    </p>
                    <p className="mt-2 text-sm text-gray-500 dark:text-gray-400">
                      We&apos;ll get back to you within one business day.
                    </p>
                  </div>
                ) : (
                  <>
                    {error ? (
                      <p className="ws-contact-panel__lead text-red-600 dark:text-red-400" role="alert">
                        {error}
                      </p>
                    ) : null}
                    <form className="ws-contact-form" onSubmit={onSubmit}>
                      <input
                        type="text"
                        name="website"
                        tabIndex={-1}
                        autoComplete="off"
                        className="hidden"
                        aria-hidden
                      />
                      <div className="ws-contact-form__row">
                        <div className="ws-contact-field">
                          <label htmlFor="contact-name">Full name</label>
                          <input id="contact-name" name="name" type="text" autoComplete="name" required />
                        </div>
                        <div className="ws-contact-field">
                          <label htmlFor="contact-email">Work email</label>
                          <input
                            id="contact-email"
                            name="email"
                            type="email"
                            autoComplete="email"
                            required
                          />
                        </div>
                      </div>
                      <div className="ws-contact-form__row">
                        <div className="ws-contact-field">
                          <label htmlFor="contact-company">Company</label>
                          <input id="contact-company" name="company" type="text" autoComplete="organization" />
                        </div>
                        <div className="ws-contact-field">
                          <label htmlFor="contact-topic">Topic</label>
                          <select id="contact-topic" name="topic" defaultValue="sales">
                            <option value="sales">Sales & demo</option>
                            <option value="support">Support</option>
                            <option value="partnership">Partnership</option>
                            <option value="other">Other</option>
                          </select>
                        </div>
                      </div>
                      <div className="ws-contact-field">
                        <label htmlFor="contact-message">Message</label>
                        <textarea id="contact-message" name="message" required />
                      </div>
                      <button
                        type="submit"
                        disabled={submitting}
                        className="ws-btn-primary ws-btn-pill ws-hero-btn ws-contact-form__submit"
                      >
                        {submitting ? 'Sending…' : 'Submit message'}
                      </button>
                    </form>
                  </>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="ws-contact-touch ws-section px-4 py-12 sm:px-6 lg:py-16">
        <div className="mx-auto max-w-7xl">
          <div className="ws-contact-touch__panel ws-contact-panel">
            <div className="ws-contact-touch__head">
              <h2 className="ws-contact-panel__title ws-contact-touch__title">Get in touch</h2>
              <p className="ws-contact-panel__lead ws-contact-touch__lead">
                Pick the channel that fits — or send a message above and we&apos;ll route it to the right
                team.
              </p>
            </div>
            <div className="ws-contact-channels ws-contact-channels--grid">
              {contactChannels.map((channel) => (
                <div key={channel.title} className="ws-contact-channel">
                  <h3>{channel.title}</h3>
                  <p>{channel.description}</p>
                  <a href={channel.href}>{channel.label}</a>
                </div>
              ))}
            </div>
            <ul className="ws-contact-offices ws-contact-offices--row">
              {contactOffices.map((office) => (
                <li key={office.region}>
                  <strong>{office.region}</strong>
                  {office.detail}
                </li>
              ))}
            </ul>
          </div>

          <div className="ws-contact-map">
            <iframe
              title="Advancall on Google Maps"
              src={contactMapEmbedUrl}
              className="ws-contact-map__iframe"
              loading="lazy"
              referrerPolicy="no-referrer-when-downgrade"
              allowFullScreen
            />
          </div>
        </div>
      </section>
    </article>
  );
}
