import { useId } from 'react';
import type { EmbedAvatarId } from './embedAvatars';
import './embedAvatarStyles.css';

type Props = {
  id: EmbedAvatarId;
  size?: number;
  className?: string;
  animated?: boolean;
  showGlow?: boolean;
};

/** White chibi robot — dark visor, glowing cyan eyes (matches user reference photo). */
export function EmbedAvatar({ id, size = 64, className = '', animated = true, showGlow = false }: Props) {
  const uid = useId().replace(/:/g, '');
  const animClass = animated ? `embed-avatar--${id}` : 'embed-avatar--static';
  const glowId = `embedBotGlow-${uid}`;
  const bodyId = `embedBotBody-${uid}`;
  const shadowId = `embedBotShadow-${uid}`;

  return (
    <svg
      viewBox="0 0 100 120"
      width={size}
      height={size * 1.2}
      className={`embed-avatar-root ${animClass} ${className}`.trim()}
      aria-hidden="true"
    >
      <defs>
        <radialGradient id={glowId} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#22d3ee" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#22d3ee" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={bodyId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#e2e8f0" />
        </linearGradient>
        <filter id={shadowId} x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="0" dy="2" stdDeviation="2" floodColor="#0f172a" floodOpacity="0.12" />
        </filter>
      </defs>

      {showGlow && (
        <circle cx="50" cy="62" r="38" fill={`url(#${glowId})`} className="embed-avatar-glow" />
      )}

      <g className="embed-avatar-body" filter={`url(#${shadowId})`}>
        <ellipse cx="50" cy="78" rx="22" ry="26" fill={`url(#${bodyId})`} stroke="#cbd5e1" strokeWidth="1" />
        <rect x="34" y="68" width="32" height="3" rx="1.5" fill="#22d3ee" opacity="0.85" />

        <rect x="28" y="24" width="44" height="38" rx="14" fill={`url(#${bodyId})`} stroke="#cbd5e1" strokeWidth="1" />
        <circle cx="28" cy="42" r="5" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" />
        <circle cx="72" cy="42" r="5" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" />

        <rect x="34" y="34" width="32" height="18" rx="8" fill="#1e293b" />
        <path
          d="M 40 42 Q 44 36 48 42"
          fill="none"
          stroke="#22d3ee"
          strokeWidth="2.5"
          strokeLinecap="round"
          className="embed-avatar-eye"
        />
        <path
          d="M 52 42 Q 56 36 60 42"
          fill="none"
          stroke="#22d3ee"
          strokeWidth="2.5"
          strokeLinecap="round"
          className="embed-avatar-eye"
        />
        <circle cx="50" cy="47" r="2" fill="#22d3ee" className="embed-avatar-eye" />

        {id === 'robot_support' && (
          <>
            <path d="M 24 38 Q 50 22 76 38" fill="none" stroke="#64748b" strokeWidth="2.5" strokeLinecap="round" />
            <rect x="22" y="36" width="8" height="10" rx="3" fill="#475569" />
            <line x1="18" y1="40" x2="22" y2="40" stroke="#475569" strokeWidth="2" strokeLinecap="round" />
          </>
        )}
        {id === 'robot_business' && (
          <>
            <path d="M 46 68 L 50 76 L 54 68 Z" fill="#6366f1" />
            <rect x="47" y="76" width="6" height="5" rx="1" fill="#6366f1" />
          </>
        )}

        <g className="embed-avatar-arm-left">
          {renderLeftArm(id)}
        </g>
        <g className="embed-avatar-arm-right">
          {renderRightArm(id)}
        </g>
      </g>
    </svg>
  );
}

function renderLeftArm(id: EmbedAvatarId) {
  if (id === 'robot_excited') {
    return (
      <ellipse cx="26" cy="52" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" transform="rotate(-35 26 52)" />
    );
  }
  if (id === 'robot_thinking') {
    return (
      <ellipse cx="38" cy="48" rx="7" ry="9" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" transform="rotate(-10 38 48)" />
    );
  }
  return (
    <ellipse cx="28" cy="62" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" transform="rotate(12 28 62)" />
  );
}

function renderRightArm(id: EmbedAvatarId) {
  if (id === 'robot_excited') {
    return (
      <ellipse cx="74" cy="52" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" transform="rotate(35 74 52)" />
    );
  }
  if (id === 'robot_thinking') {
    return (
      <ellipse cx="62" cy="44" rx="7" ry="9" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" transform="rotate(-55 62 44)" />
    );
  }
  if (id === 'robot_wave' || id === 'robot_classic' || id === 'robot_support') {
    return (
      <ellipse cx="72" cy="50" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" transform="rotate(-28 72 50)" />
    );
  }
  return (
    <ellipse cx="72" cy="62" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" strokeWidth="1" transform="rotate(-12 72 62)" />
  );
}

export default EmbedAvatar;
