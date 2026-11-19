import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { notices } from '../data/homeContent';

export default function NotificationBar() {
  const [index, setIndex] = useState(0);
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    if (dismissed) return undefined;
    const timer = window.setInterval(() => {
      setIndex((i) => (i + 1) % notices.length);
    }, 6000);
    return () => window.clearInterval(timer);
  }, [dismissed]);

  if (dismissed) return null;

  return (
    <div className="ws-promo-bar">
      <div className="ws-promo-bar__inner">
        <p className="ws-promo-bar__text">{notices[index].text}</p>
        <a href="#pricing" className="ws-promo-bar__cta">
          Learn more
        </a>
        <button
          type="button"
          className="ws-promo-bar__close"
          onClick={() => setDismissed(true)}
          aria-label="Dismiss announcement"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
