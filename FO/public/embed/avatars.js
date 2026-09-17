/**
 * Embed robot avatars for widget.js (mirrors React EmbedAvatar component).
 */
(function (global) {
  var AVATAR_CSS = [
    '@keyframes scw-avatar-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-3px)}}',
    '@keyframes scw-avatar-wave{0%,100%{transform:rotate(0deg)}25%{transform:rotate(-18deg)}75%{transform:rotate(22deg)}}',
    '@keyframes scw-avatar-wave-alt{0%,100%{transform:rotate(8deg)}50%{transform:rotate(-14deg)}}',
    '@keyframes scw-avatar-bob{0%,100%{transform:translateY(0) scale(1)}50%{transform:translateY(-2px) scale(1.02)}}',
    '@keyframes scw-avatar-blink{0%,88%,100%{opacity:1}92%,96%{opacity:.35}}',
    '@keyframes scw-avatar-think{0%,100%{opacity:.55}50%{opacity:1}}',
    '.scw-avatar-svg{display:block;overflow:visible}',
    '.scw-avatar-body{transform-origin:50px 72px;animation:scw-avatar-float 3s ease-in-out infinite}',
    '.scw-avatar-eye{animation:scw-avatar-blink 4s ease-in-out infinite}',
    '.scw-avatar-arm-r{transform-origin:68px 58px}',
    '.scw-avatar-arm-l{transform-origin:32px 58px}',
    '.scw-avatar--robot_classic .scw-avatar-arm-r{animation:scw-avatar-wave 1.8s ease-in-out infinite}',
    '.scw-avatar--robot_wave .scw-avatar-arm-r{animation:scw-avatar-wave 1.2s ease-in-out infinite}',
    '.scw-avatar--robot_wave .scw-avatar-body{animation:scw-avatar-bob 2s ease-in-out infinite}',
    '.scw-avatar--robot_support .scw-avatar-arm-r{animation:scw-avatar-wave-alt 2.2s ease-in-out infinite}',
    '.scw-avatar--robot_excited .scw-avatar-body{animation:scw-avatar-bob 1.4s ease-in-out infinite}',
    '.scw-avatar--robot_excited .scw-avatar-arm-l,.scw-avatar--robot_excited .scw-avatar-arm-r{animation:scw-avatar-wave-alt 1.6s ease-in-out infinite}',
    '.scw-avatar--robot_thinking .scw-avatar-eye{animation:scw-avatar-think 2.8s ease-in-out infinite}',
    '.scw-bubble .scw-avatar-wrap{width:62px;height:74px;display:flex;align-items:center;justify-content:center}',
    '.scw-bubble .scw-avatar-svg{width:62px;height:74px}',
  ].join('\n');

  var VALID = ['robot_classic', 'robot_wave', 'robot_support', 'robot_business', 'robot_excited', 'robot_thinking'];

  function normalize(id) {
    return VALID.indexOf(id) >= 0 ? id : 'robot_wave';
  }

  function armLeft(id) {
    if (id === 'robot_excited') return '<ellipse cx="26" cy="52" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" transform="rotate(-35 26 52)"/>';
    if (id === 'robot_thinking') return '<ellipse cx="38" cy="48" rx="7" ry="9" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" transform="rotate(-10 38 48)"/>';
    return '<ellipse cx="28" cy="62" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" transform="rotate(12 28 62)"/>';
  }

  function armRight(id) {
    if (id === 'robot_excited') return '<ellipse cx="74" cy="52" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" transform="rotate(35 74 52)"/>';
    if (id === 'robot_thinking') return '<ellipse cx="62" cy="44" rx="7" ry="9" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" transform="rotate(-55 62 44)"/>';
    if (id === 'robot_wave' || id === 'robot_classic' || id === 'robot_support') {
      return '<ellipse cx="72" cy="50" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" transform="rotate(-28 72 50)"/>';
    }
    return '<ellipse cx="72" cy="62" rx="7" ry="10" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1" transform="rotate(-12 72 62)"/>';
  }

  function extras(id) {
    if (id === 'robot_support') {
      return '<path d="M 24 38 Q 50 22 76 38" fill="none" stroke="#64748b" stroke-width="2.5" stroke-linecap="round"/>'
        + '<rect x="22" y="36" width="8" height="10" rx="3" fill="#475569"/>'
        + '<line x1="18" y1="40" x2="22" y2="40" stroke="#475569" stroke-width="2" stroke-linecap="round"/>';
    }
    if (id === 'robot_business') {
      return '<path d="M 46 68 L 50 76 L 54 68 Z" fill="#6366f1"/><rect x="47" y="76" width="6" height="5" rx="1" fill="#6366f1"/>';
    }
    return '';
  }

  function render(id) {
    id = normalize(id);
    return '<div class="scw-avatar-wrap">'
      + '<svg class="scw-avatar-svg scw-avatar--' + id + '" viewBox="0 0 100 120" aria-hidden="true">'
      + '<defs>'
      + '<linearGradient id="scwBotBody" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="#ffffff"/><stop offset="100%" stop-color="#e2e8f0"/></linearGradient>'
      + '</defs>'
      + '<g class="scw-avatar-body">'
      + '<ellipse cx="50" cy="78" rx="22" ry="26" fill="url(#scwBotBody)" stroke="#cbd5e1" stroke-width="1"/>'
      + '<rect x="34" y="68" width="32" height="3" rx="1.5" fill="#22d3ee" opacity="0.85"/>'
      + '<rect x="28" y="24" width="44" height="38" rx="14" fill="url(#scwBotBody)" stroke="#cbd5e1" stroke-width="1"/>'
      + '<circle cx="28" cy="42" r="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
      + '<circle cx="72" cy="42" r="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
      + '<rect x="34" y="34" width="32" height="18" rx="8" fill="#1e293b"/>'
      + '<path d="M 40 42 Q 44 36 48 42" fill="none" stroke="#22d3ee" stroke-width="2.5" stroke-linecap="round" class="scw-avatar-eye"/>'
      + '<path d="M 52 42 Q 56 36 60 42" fill="none" stroke="#22d3ee" stroke-width="2.5" stroke-linecap="round" class="scw-avatar-eye"/>'
      + '<circle cx="50" cy="47" r="2" fill="#22d3ee" class="scw-avatar-eye"/>'
      + extras(id)
      + '<g class="scw-avatar-arm-l">' + armLeft(id) + '</g>'
      + '<g class="scw-avatar-arm-r">' + armRight(id) + '</g>'
      + '</g></svg></div>';
  }

  global.SCWAvatars = { css: AVATAR_CSS, render: render, normalize: normalize };
})(typeof window !== 'undefined' ? window : this);
