/**
 * Customer Support Chat Widget - Floating Bubble
 *
 * Usage (floating bubble - recommended):
 *   <script src="https://yoursite.com/embed/widget.js"
 *     data-tenant="TENANT_ID"
 *     data-color="6366f1"
 *     data-template="template_1"
 *     data-agent="Support"
 *     data-position="bottom-right">
 *   </script>
 *
 * Usage (inline web component - legacy):
 *   <support-chat-widget></support-chat-widget>
 */
(function () {
  var script = document.currentScript;
  if (!script) return;

  var tenant = script.getAttribute('data-tenant') || '';
  var color = script.getAttribute('data-color') || '6366f1';
  var template = script.getAttribute('data-template') || 'template_1';
  var agent = script.getAttribute('data-agent') || 'Support';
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
    + '&agent=' + encodeURIComponent(agent);

  var isRight = position !== 'bottom-left';

  // SVG icons
  var chatSvg = '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>';
  var closeSvg = '<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>';

  // Inject styles
  var style = document.createElement('style');
  style.textContent = [
    '.scw-bubble{position:fixed;bottom:24px;z-index:99999;width:60px;height:60px;border-radius:50%;border:none;cursor:pointer;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 24px rgba(0,0,0,0.25);transition:transform 0.3s ease,box-shadow 0.3s ease;}',
    '.scw-bubble:hover{transform:scale(1.08);box-shadow:0 6px 32px rgba(0,0,0,0.3);}',
    '.scw-bubble.' + (isRight ? 'scw-right' : 'scw-left') + '{' + (isRight ? 'right' : 'left') + ':24px;}',
    '.scw-popup{position:fixed;bottom:100px;z-index:99998;width:400px;height:560px;border-radius:16px;overflow:hidden;box-shadow:0 8px 48px rgba(0,0,0,0.2);opacity:0;transform:translateY(20px) scale(0.95);transition:opacity 0.3s ease,transform 0.3s ease;pointer-events:none;border:1px solid #e5e7eb;}',
    '.scw-popup.scw-open{opacity:1;transform:translateY(0) scale(1);pointer-events:auto;}',
    '.scw-popup.' + (isRight ? 'scw-right' : 'scw-left') + '{' + (isRight ? 'right' : 'left') + ':24px;}',
    '.scw-popup iframe{width:100%;height:100%;border:none;}',
    '@media(max-width:480px){',
    '  .scw-popup{width:calc(100vw - 24px);height:calc(100vh - 140px);' + (isRight ? 'right' : 'left') + ':12px;bottom:90px;border-radius:12px;}',
    '  .scw-bubble{bottom:16px;' + (isRight ? 'right' : 'left') + ':16px;width:54px;height:54px;}',
    '}',
  ].join('\n');
  document.head.appendChild(style);

  // Create popup
  var popup = document.createElement('div');
  popup.className = 'scw-popup ' + (isRight ? 'scw-right' : 'scw-left');
  var iframe = document.createElement('iframe');
  iframe.src = embedUrl;
  iframe.title = agent + ' Chat';
  iframe.allow = 'clipboard-write';
  popup.appendChild(iframe);
  document.body.appendChild(popup);

  // Create floating bubble
  var bubble = document.createElement('button');
  bubble.className = 'scw-bubble ' + (isRight ? 'scw-right' : 'scw-left');
  bubble.style.backgroundColor = colorHex;
  bubble.innerHTML = chatSvg;
  bubble.setAttribute('aria-label', 'Open chat');
  bubble.title = 'Chat with ' + agent;
  document.body.appendChild(bubble);

  var isOpen = false;
  bubble.addEventListener('click', function () {
    isOpen = !isOpen;
    if (isOpen) {
      popup.classList.add('scw-open');
      bubble.innerHTML = closeSvg;
      bubble.setAttribute('aria-label', 'Close chat');
    } else {
      popup.classList.remove('scw-open');
      bubble.innerHTML = chatSvg;
      bubble.setAttribute('aria-label', 'Open chat');
    }
  });

  // Legacy web component support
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
