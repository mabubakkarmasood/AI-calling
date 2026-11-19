import { Link } from 'react-router-dom';

export const ADVANCALL_WORDMARK_SRC = '/website/advancall-wordmark.png?v=10';
export const ADVANCALL_WORDMARK_SRC_2X = '/website/advancall-wordmark@2x.png?v=10';

type WebsiteLogoProps = {
  className?: string;
  imageClassName?: string;
  to?: string;
};

/** Official Advancall logo (icon + wordmark). */
export default function WebsiteLogo({
  className = '',
  imageClassName = '',
  to = '/',
}: WebsiteLogoProps) {
  return (
    <Link
      to={to}
      className={`ws-site-logo ws-site-logo--wordmark ${className}`.trim()}
      aria-label="Advancall home"
    >
      <img
        src={ADVANCALL_WORDMARK_SRC}
        srcSet={`${ADVANCALL_WORDMARK_SRC} 1x, ${ADVANCALL_WORDMARK_SRC_2X} 2x`}
        alt="Advancall"
        className={`ws-site-logo__img ${imageClassName}`.trim()}
        height={45}
        decoding="async"
      />
    </Link>
  );
}
