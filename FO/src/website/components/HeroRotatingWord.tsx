import { useEffect, useState } from 'react';
import { cn } from '../../lib/utils';

const ROTATING_WORDS = ['Voice AI', 'campaign', 'chatbots', 'WhatsApp'] as const;

const HOLD_MS = 2800;
const ANIM_MS = 450;

export default function HeroRotatingWord() {
  const [index, setIndex] = useState(0);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    const tick = window.setInterval(() => {
      setLeaving(true);
      window.setTimeout(() => {
        setIndex((i) => (i + 1) % ROTATING_WORDS.length);
        setLeaving(false);
      }, ANIM_MS);
    }, HOLD_MS + ANIM_MS);

    return () => window.clearInterval(tick);
  }, []);

  return (
    <span className="ws-hero-rotate" aria-live="polite">
      <span className="ws-hero-rotate__sizer" aria-hidden>
        {ROTATING_WORDS.map((word) => (
          <span key={word}>{word}</span>
        ))}
      </span>
      <span
        key={index}
        className={cn(
          'ws-hero-rotate__word ws-gradient-text',
          leaving && 'ws-hero-rotate__word--leave',
        )}
      >
        {ROTATING_WORDS[index]}
      </span>
    </span>
  );
}
