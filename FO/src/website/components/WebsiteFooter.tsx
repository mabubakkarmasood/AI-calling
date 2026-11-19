import { Link } from 'react-router-dom';
import FooterSocialIcon from './FooterSocialIcon';
import { aboutNavHref, contactNavHref, footerSocialLinks } from '../data/homeContent';
import { demoAgents } from '../data/demoAgents';
import { ADVANCALL_WORDMARK_SRC, ADVANCALL_WORDMARK_SRC_2X } from './WebsiteLogo';

function FooterLogo() {
  return (
    <a className="brand brand--wordmark" href="/" aria-label="Advancall home">
      <img
        src={ADVANCALL_WORDMARK_SRC}
        srcSet={`${ADVANCALL_WORDMARK_SRC} 1x, ${ADVANCALL_WORDMARK_SRC_2X} 2x`}
        alt="Advancall"
        className="brand__wordmark"
        height={41}
        decoding="async"
      />
    </a>
  );
}

export default function WebsiteFooter() {
  const hash = (id: string) => `/#${id}`;

  return (
    <footer className="footer">
      <div className="container footer-grid">
        <div>
          <FooterLogo />
          <p>AI agents. Real conversations. Measurable growth.</p>
          <div className="socials">
            {footerSocialLinks.map((item) => (
              <a
                key={item.icon}
                href={item.href}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={item.label}
              >
                <FooterSocialIcon icon={item.icon} />
              </a>
            ))}
          </div>
        </div>
        <div>
          <strong>Product</strong>
          <a href={hash('platform-features')}>Features</a>
          <a href={hash('native-integrations')}>Integrations</a>
          <a href={hash('pricing')}>Pricing</a>
        </div>
        <div className="footer-col footer-col--agents">
          <strong>AI agents</strong>
          <nav className="footer-agents" aria-label="Advancall AI agents">
            {demoAgents.map((agent) => (
              <a key={agent.id} href={`/demo/${agent.id}`}>
                {agent.name}
              </a>
            ))}
          </nav>
        </div>
        <div>
          <strong>Resources</strong>
          <a href="#">Docs</a>
          <a href="#">Help Center</a>
          <a href="#">API</a>
        </div>
        <div>
          <strong>Company</strong>
          <a href={aboutNavHref.main}>About</a>
          <a href={contactNavHref.main}>Contact</a>
        </div>
        <div className="newsletter">
          <strong>Get product updates</strong>
          <div>
            <input placeholder="Your email address" aria-label="Email for product updates" />
            <button type="button">Subscribe</button>
          </div>
          <small>No spam. Just the good stuff.</small>
        </div>
      </div>
      <div className="container footer-bottom">
        <span>© 2026 ADVANCALL. All rights reserved.</span>
        <span className="footer-legal-links">
          <Link to="/privacy">Privacy Policy</Link>
          <Link to="/terms">Terms of Service</Link>
        </span>
      </div>
      <div className="container footer-divider" aria-hidden="true" />
    </footer>
  );
}
