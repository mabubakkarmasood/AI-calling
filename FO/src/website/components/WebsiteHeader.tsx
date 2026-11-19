import { Link } from 'react-router-dom';
import { aboutNavHref, contactNavHref, headerPhone, navLinks } from '../data/homeContent';
import WebsiteLogo from './WebsiteLogo';

const homeBase = '/';

export default function WebsiteHeader() {
  return (
    <header className="ws-site-header">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="ws-site-header__main">
          <WebsiteLogo />

          <nav className="ws-site-header__nav hidden lg:flex">
            {navLinks.map((link) => (
              <a
                key={link.href}
                href={`${homeBase}${link.href}`}
                className="ws-site-header__nav-link"
              >
                {link.label}
              </a>
            ))}
            <Link to={aboutNavHref.main} className="ws-site-header__nav-link">
              About
            </Link>
            <Link to={contactNavHref.main} className="ws-site-header__nav-link">
              Contact us
            </Link>
          </nav>

          <div className="ws-site-header__right">
            <div className="ws-site-header__utilities hidden xl:flex">
              <a href={`tel:${headerPhone.replace(/\D/g, '')}`} className="ws-site-header__phone">
                Talk to an expert: <strong>{headerPhone}</strong>
              </a>
            </div>

            <div className="ws-site-header__main-actions">
              <Link to="/login" className="ws-site-header__login">
                Sign in
              </Link>
              <Link to="/register" className="ws-btn-primary ws-btn-pill ws-site-header__cta">
                Sign up
              </Link>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}
