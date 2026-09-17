import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, Sparkles } from 'lucide-react';
import { notices } from '../data/homeContent';

export default function NotificationBar() {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    const t = setInterval(() => setIndex((i) => (i + 1) % notices.length), 5000);
    return () => clearInterval(t);
  }, []);

  const prev = () => setIndex((i) => (i - 1 + notices.length) % notices.length);
  const next = () => setIndex((i) => (i + 1) % notices.length);

  return (
    <div
      className="ws-glass relative z-50 border-b px-4 py-2.5 text-sm font-medium"
      style={{
        background: 'var(--ws-notice-bg)',
        borderColor: 'var(--ws-notice-border)',
        color: 'var(--ws-notice-text)',
      }}
    >
      <div className="mx-auto flex max-w-7xl items-center justify-center gap-3">
        <button type="button" onClick={prev} className="rounded p-1 opacity-70 hover:opacity-100" aria-label="Previous notice">
          <ChevronLeft className="h-4 w-4" />
        </button>
        <Sparkles className="h-4 w-4 shrink-0" />
        <p className="min-w-0 flex-1 text-center transition-opacity duration-300">{notices[index].text}</p>
        <button type="button" onClick={next} className="rounded p-1 opacity-70 hover:opacity-100" aria-label="Next notice">
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
