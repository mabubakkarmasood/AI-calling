import type { ReactNode } from 'react';
import { ArrowRight } from 'lucide-react';

interface GlassPillButtonProps {
  href: string;
  children: ReactNode;
  variant?: 'dark' | 'glass';
  className?: string;
}

export default function GlassPillButton({
  href,
  children,
  variant = 'dark',
  className = '',
}: GlassPillButtonProps) {
  const base =
    variant === 'dark'
      ? 'ws-btn-primary ws-btn-pill'
      : 'ws-btn-glass ws-btn-pill';

  return (
    <a
      href={href}
      className={`${base} group inline-flex items-center gap-3 px-6 py-3.5 text-sm font-semibold sm:px-8 sm:py-4 sm:text-base ${className}`}
    >
      <span>{children}</span>
      <ArrowRight className="h-4 w-4 shrink-0 transition-transform group-hover:translate-x-1 sm:h-5 sm:w-5" />
    </a>
  );
}
