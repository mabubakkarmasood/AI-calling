/**
 * Customer Support Chat Widget - Floating Bubble with robot avatar
 *
 * Usage:
 *   <script src="https://yoursite.com/embed/widget.js"
 *     data-tenant="TENANT_ID"
 *     data-project="CHAT_PROJECT_ID"
 *     data-color="6366f1"
 *     data-template="template_1"
 *     data-agent="Support"
 *     data-avatar="robot_wave"
 *     data-position="bottom-right"
 *     defer></script>
 */
(function () {
  var script = document.currentScript;
  if (!script) return;

  var tenant = script.getAttribute('data-tenant') || '';
  var color = script.getAttribute('data-color') || '6366f1';
  var template = script.getAttribute('data-template') || 'template_1';
  var agent = script.getAttribute('data-agent') || 'Support';
  var avatar = script.getAttribute('data-avatar') || 'robot_wave';
  var project = script.getAttribute('data-project') || '';
  var position = script.getAttribute('data-position') || 'bottom-right';

  var colorHex = color.charAt(0) === '#' ? color : '#' + color;

  var base = '';
  if (script.src) {
    try { base = new URL(script.src).origin; } catch (e) {}
  }
  if (!base) base = window.location.origin;

  var embedUrl = base + '/embed/chat/' + tenant
    + '?color=' + encodeURIComponent(color)
    + '&template=' + encodeURIComponent(template)
    + '&agent=' + encodeURIComponent(agent)
    + '&avatar=' + encodeURIComponent(avatar)
    + (project ? '&project=' + encodeURIComponent(project) : '');

  var isRight = position !== 'bottom-left';
  var uidCounter = 0;

  var closeSvg = '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>';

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
    '.scw-bubble .scw-avatar-wrap{width:68px;height:82px;display:flex;align-items:center;justify-content:center}',
    '.scw-bubble .scw-avatar-svg{width:68px;height:82px}',
  ].join('\n');

  var VALID_AVATARS = ['robot_classic', 'robot_wave', 'robot_support', 'robot_business', 'robot_excited', 'robot_thinking'];

  function normalizeAvatar(id) {
    return VALID_AVATARS.indexOf(id) >= 0 ? id : 'robot_wave';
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

  function avatarExtras(id) {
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

  function renderAvatar(id) {
    id = normalizeAvatar(id);
    var gradId = 'scwBotBody' + (++uidCounter);
    return '<div class="scw-avatar-wrap">'
      + '<svg class="scw-avatar-svg scw-avatar--' + id + '" viewBox="0 0 100 120" aria-hidden="true">'
      + '<defs><linearGradient id="' + gradId + '" x1="0%" y1="0%" x2="100%" y2="100%">'
      + '<stop offset="0%" stop-color="#ffffff"/><stop offset="100%" stop-color="#e2e8f0"/></linearGradient></defs>'
      + '<g class="scw-avatar-body">'
      + '<ellipse cx="50" cy="78" rx="22" ry="26" fill="url(#' + gradId + ')" stroke="#cbd5e1" stroke-width="1"/>'
      + '<rect x="34" y="68" width="32" height="3" rx="1.5" fill="#22d3ee" opacity="0.85"/>'
      + '<rect x="28" y="24" width="44" height="38" rx="14" fill="url(#' + gradId + ')" stroke="#cbd5e1" stroke-width="1"/>'
      + '<circle cx="28" cy="42" r="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
      + '<circle cx="72" cy="42" r="5" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1"/>'
      + '<rect x="34" y="34" width="32" height="18" rx="8" fill="#1e293b"/>'
      + '<path d="M 40 42 Q 44 36 48 42" fill="none" stroke="#22d3ee" stroke-width="2.5" stroke-linecap="round" class="scw-avatar-eye"/>'
      + '<path d="M 52 42 Q 56 36 60 42" fill="none" stroke="#22d3ee" stroke-width="2.5" stroke-linecap="round" class="scw-avatar-eye"/>'
      + '<circle cx="50" cy="47" r="2" fill="#22d3ee" class="scw-avatar-eye"/>'
      + avatarExtras(id)
      + '<g class="scw-avatar-arm-l">' + armLeft(id) + '</g>'
      + '<g class="scw-avatar-arm-r">' + armRight(id) + '</g>'
      + '</g></svg></div>';
  }

  var style = document.createElement('style');
  style.textContent = [
    AVATAR_CSS,
    '.scw-bubble{position:fixed;bottom:24px;z-index:99999;width:76px;height:76px;border-radius:50%;border:none;cursor:pointer;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 20px rgba(0,0,0,0.18);transition:transform 0.3s ease,box-shadow 0.3s ease;background:transparent;overflow:visible;padding:0;}',
    '.scw-bubble.scw-open-mode{width:60px;height:60px;background:' + colorHex + ';}',
    '.scw-bubble:hover{transform:scale(1.08);box-shadow:0 6px 28px rgba(0,0,0,0.22);}',
    '.scw-bubble.' + (isRight ? 'scw-right' : 'scw-left') + '{' + (isRight ? 'right' : 'left') + ':24px;}',
    '.scw-popup{position:fixed;bottom:108px;z-index:99998;width:400px;height:560px;border-radius:16px;overflow:hidden;box-shadow:0 8px 48px rgba(0,0,0,0.2);opacity:0;transform:translateY(20px) scale(0.95);transition:opacity 0.3s ease,transform 0.3s ease;pointer-events:none;border:1px solid #e5e7eb;}',
    '.scw-popup.scw-open{opacity:1;transform:translateY(0) scale(1);pointer-events:auto;}',
    '.scw-popup.' + (isRight ? 'scw-right' : 'scw-left') + '{' + (isRight ? 'right' : 'left') + ':24px;}',
    '.scw-popup iframe{width:100%;height:100%;border:none;}',
    '@media(max-width:480px){',
    '  .scw-popup{width:calc(100vw - 24px);height:calc(100vh - 140px);' + (isRight ? 'right' : 'left') + ':12px;bottom:96px;border-radius:12px;}',
    '  .scw-bubble{bottom:16px;' + (isRight ? 'right' : 'left') + ':16px;}',
    '}',
  ].join('\n');
  document.head.appendChild(style);

  var popup = document.createElement('div');
  popup.className = 'scw-popup ' + (isRight ? 'scw-right' : 'scw-left');
  var iframe = document.createElement('iframe');
  iframe.src = embedUrl;
  iframe.title = agent + ' Chat';
  iframe.allow = 'clipboard-write';
  popup.appendChild(iframe);
  document.body.appendChild(popup);

  var bubble = document.createElement('button');
  bubble.type = 'button';
  bubble.className = 'scw-bubble ' + (isRight ? 'scw-right' : 'scw-left');
  bubble.innerHTML = renderAvatar(avatar);
  bubble.setAttribute('aria-label', 'Open chat with ' + agent);
  bubble.title = 'Chat with ' + agent;
  document.body.appendChild(bubble);

  var isOpen = false;
  bubble.addEventListener('click', function () {
    isOpen = !isOpen;
    if (isOpen) {
      popup.classList.add('scw-open');
      bubble.classList.add('scw-open-mode');
      bubble.innerHTML = closeSvg;
      bubble.setAttribute('aria-label', 'Close chat');
    } else {
      popup.classList.remove('scw-open');
      bubble.classList.remove('scw-open-mode');
      bubble.innerHTML = renderAvatar(avatar);
      bubble.setAttribute('aria-label', 'Open chat with ' + agent);
    }
  });

  if (!customElements.get('support-chat-widget')) {
    customElements.define('support-chat-widget', class extends HTMLElement {
      connectedCallback() {
        var el = document.createElement('iframe');
        el.src = embedUrl;
        el.width = '400';
        el.height = '500';
        el.frameBorder = '0';
        el.style.cssText = 'border-radius:12px;border:1px solid #e5e7eb;display:block;';
        this.appendChild(el);
      }
    });
  }
})();
