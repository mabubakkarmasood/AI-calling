import { useRef } from 'react';
import { motion, useInView } from 'framer-motion';
import { ArrowUpRight, Github, Linkedin, Twitter } from 'lucide-react';

const footerLinks = {
  Product: [
    { label: 'Features', href: '#features' },
    { label: 'Integrations', href: '#integrations' },
    { label: 'Pricing', href: '#pricing' },
  ],
  Company: [
    { label: 'About', href: '#about' },
    { label: 'Contact', href: '#' },
    { label: 'Careers', href: '#' },
  ],
  Legal: [
    { label: 'Privacy', href: '#' },
    { label: 'Terms', href: '#' },
    { label: 'Security', href: '#' },
  ],
};

const socialLinks = [
  { icon: Twitter, label: 'Twitter', href: '#' },
  { icon: Linkedin, label: 'LinkedIn', href: '#' },
  { icon: Github, label: 'GitHub', href: '#' },
];

export default function WebsiteFooter() {
  const footerRef = useRef<HTMLElement>(null);
  const inView = useInView(footerRef, { once: true, margin: '-40px' });

  return (
    <footer ref={footerRef} className="ws-footer px-4 pb-8 pt-10 sm:px-6 sm:pb-10">
      <div className="ws-footer__glow" aria-hidden />

      <div className="relative mx-auto max-w-7xl">
        <motion.div
          className="ws-footer-cta"
          initial={{ opacity: 0, y: 24 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.5 }}
        >
          <div>
            <p className="ws-footer-cta__eyebrow">Get started today</p>
            <h3 className="ws-footer-cta__title">Ready to scale every conversation?</h3>
            <p className="ws-footer-cta__copy">
              Launch AI voice, WhatsApp commerce, and campaigns from one enterprise platform.
            </p>
          </div>

          <div className="ws-footer-cta__actions">
            <a href="/register" className="ws-btn-primary ws-btn-pill ws-footer-cta__btn">
              Create account
            </a>
            <a href="/login" className="ws-footer-cta__link">
              Log in
              <ArrowUpRight className="h-4 w-4" />
            </a>
          </div>
        </motion.div>

        <motion.div
          className="ws-footer-panel"
          initial={{ opacity: 0, y: 28 }}
          animate={inView ? { opacity: 1, y: 0 } : {}}
          transition={{ duration: 0.55, delay: 0.08 }}
        >
          <div className="grid gap-10 md:grid-cols-2 lg:grid-cols-5 lg:gap-8">
            <div className="lg:col-span-2">
              <a href="#" className="ws-footer-brand">
                <span className="ws-logo-mark flex h-9 w-9 items-center justify-center rounded-xl text-sm font-bold shadow-lg">
                  A
                </span>
                <span>Advancall</span>
              </a>

              <p className="ws-text-muted mt-4 max-w-sm text-sm leading-relaxed">
                Enterprise AI calling, WhatsApp commerce, and intelligent campaigns — built for teams
                that move fast.
              </p>

              <div className="mt-6 flex gap-3">
                {socialLinks.map(({ icon: Icon, label, href }) => (
                  <a
                    key={label}
                    href={href}
                    className="ws-footer-social"
                    aria-label={label}
                  >
                    <Icon className="h-4 w-4" />
                  </a>
                ))}
              </div>
            </div>

            {Object.entries(footerLinks).map(([title, links], columnIndex) => (
              <div key={title} className="ws-footer-column">
                <h4 className="ws-footer-column__title">{title}</h4>
                <ul className="ws-footer-column__list">
                  {links.map((link, linkIndex) => (
                    <motion.li
                      key={link.label}
                      initial={{ opacity: 0, x: -10 }}
                      animate={inView ? { opacity: 1, x: 0 } : {}}
                      transition={{ duration: 0.35, delay: 0.14 + columnIndex * 0.05 + linkIndex * 0.04 }}
                    >
                      <a href={link.href} className="ws-footer-link">
                        <span>{link.label}</span>
                        <ArrowUpRight className="h-3.5 w-3.5" />
                      </a>
                    </motion.li>
                  ))}
                </ul>
              </div>
            ))}
          </div>

          <div className="ws-footer-bottom">
            <p className="ws-footer-bottom__copy">
              &copy; {new Date().getFullYear()} Advancall. All rights reserved.
            </p>
            <div className="ws-footer-bottom__links">
              <a href="/login">Log in</a>
              <span aria-hidden>&middot;</span>
              <a href="/register">Create account</a>
            </div>
          </div>
        </motion.div>
      </div>
    </footer>
  );
}
