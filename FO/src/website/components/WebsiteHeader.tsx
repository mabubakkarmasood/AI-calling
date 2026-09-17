import { useState } from 'react';
import { Menu, X } from 'lucide-react';
import { navLinks } from '../data/homeContent';

export default function WebsiteHeader() {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 px-4 pt-4">
      <div className="ws-glass-strong mx-auto flex max-w-7xl items-center justify-between rounded-2xl px-4 py-3 sm:px-6 lg:rounded-full">
        <a href="#" className="flex items-center gap-2 text-xl font-bold tracking-tight">
          <span className="ws-logo-mark flex h-9 w-9 items-center justify-center rounded-xl text-sm font-bold shadow-lg">
            A
          </span>
          <span className="hidden text-white sm:inline">Advancall</span>
        </a>

        <nav className="hidden items-center gap-8 md:flex">
          {navLinks.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="ws-text-muted text-sm font-medium transition-colors hover:text-white"
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="flex items-center gap-2 sm:gap-3">
          <a href="/login" className="ws-text-muted hidden text-sm font-medium sm:inline-block hover:text-white">
            Log in
          </a>
          <a href="/register" className="ws-btn-primary ws-btn-pill hidden px-5 py-2.5 text-sm font-semibold sm:inline-block">
            Create account
          </a>
          <button
            type="button"
            className="ws-glass rounded-xl p-2 md:hidden"
            onClick={() => setMobileOpen(!mobileOpen)}
            aria-label="Toggle menu"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="ws-glass-strong mx-auto mt-2 max-w-7xl rounded-2xl p-4 md:hidden">
          <nav className="flex flex-col gap-3">
            {navLinks.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="rounded-lg px-3 py-2 text-sm font-medium hover:bg-white/10"
                onClick={() => setMobileOpen(false)}
              >
                {link.label}
              </a>
            ))}
            <hr className="border-white/10" />
            <a href="/login" className="rounded-lg px-3 py-2 text-sm font-medium">Log in</a>
            <a href="/register" className="ws-btn-primary rounded-xl px-4 py-2.5 text-center text-sm font-semibold">
              Create account
            </a>
          </nav>
        </div>
      )}
    </header>
  );
}
