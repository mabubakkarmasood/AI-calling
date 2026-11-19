import { FormEvent, useState } from 'react';

export default function WebsiteGetStartedCta() {
  const [email, setEmail] = useState('');

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const q = email.trim() ? `?email=${encodeURIComponent(email.trim())}` : '';
    window.location.href = `/register${q}`;
  }

  return (
    <div className="ws-get-started-cta">
      <div className="ws-get-started-cta__card">
        <h2 className="ws-get-started-cta__title">Get started in less than 24 hours</h2>
        <p className="ws-get-started-cta__sub">
          Let&apos;s discuss a solution that works for your team.
        </p>

        <form className="ws-get-started-cta__form" onSubmit={handleSubmit}>
          <label className="sr-only" htmlFor="ws-get-started-email">
            Work email
          </label>
          <input
            id="ws-get-started-email"
            type="email"
            name="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Enter your work email"
            autoComplete="email"
            required
          />
          <button type="submit" className="ws-btn-primary ws-get-started-cta__submit">
            Get Started
          </button>
        </form>

        <p className="ws-get-started-cta__legal">
          By clicking &apos;Get Started&apos; you agree to Advancall&apos;s{' '}
          <a href="#">Privacy Policy</a> and <a href="#">Terms of Service</a>.
        </p>
      </div>
    </div>
  );
}
