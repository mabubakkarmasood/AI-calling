import { Facebook, Instagram, Linkedin } from 'lucide-react';
import type { FooterSocialIcon as FooterSocialIconId } from '../data/homeContent';

type Props = {
  icon: FooterSocialIconId;
  className?: string;
};

export default function FooterSocialIcon({ icon, className }: Props) {
  const cn = className ?? 'footer-social-icon';

  switch (icon) {
    case 'linkedin':
      return <Linkedin className={cn} strokeWidth={2} aria-hidden />;
    case 'instagram':
      return <Instagram className={cn} strokeWidth={2} aria-hidden />;
    case 'facebook':
      return <Facebook className={cn} strokeWidth={2} aria-hidden />;
    case 'x':
      return (
        <svg className={cn} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
          <path d="M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z" />
        </svg>
      );
    case 'medium':
      return (
        <svg className={cn} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
          <path d="M13.54 12a6.8 6.8 0 01-6.77 6.82A6.8 6.8 0 010 12a6.8 6.8 0 016.77-6.82A6.8 6.8 0 0113.54 12zM20.96 12c0 3.54-1.51 6.42-3.38 6.42-1.87 0-3.39-2.88-3.39-6.42s1.52-6.42 3.39-6.42 3.38 2.88 3.38 6.42M24 12c0 3.17-.53 5.75-1.19 5.75-.66 0-1.19-2.58-1.19-5.75S22.15 6.25 24 6.25 24 8.83 24 12z" />
        </svg>
      );
    default:
      return null;
  }
}
