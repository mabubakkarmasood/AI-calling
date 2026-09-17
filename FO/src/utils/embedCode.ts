export type EmbedCodeOptions = {
  origin: string;
  tenantId: string;
  projectId: string;
  colorHex: string;
  template: string;
  agentName: string;
  avatar: string;
};

export type EmbedCodeSnippets = {
  iframe: string;
  webComponent: string;
  wordpress: string;
  shopify: string;
};

export function buildEmbedCodes(opts: EmbedCodeOptions): EmbedCodeSnippets {
  const { origin, tenantId, projectId, colorHex, template, agentName, avatar } = opts;
  const projectQuery = `&project=${projectId}`;
  const avatarQuery = avatar ? `&avatar=${encodeURIComponent(avatar)}` : '';
  const widgetSrc = `${origin}/embed/widget.js`;

  const iframe = `<iframe
  src="${origin}/embed/chat/${tenantId}?color=${encodeURIComponent(colorHex)}&template=${template}&agent=${encodeURIComponent(agentName)}${avatarQuery}${projectQuery}"
  width="400"
  height="500"
  frameborder="0"
  style="border-radius: 12px; border: 1px solid #e5e7eb;"
></iframe>`;

  const webComponent = `<!-- Floating Chat Bubble (recommended) -->
<script src="${widgetSrc}" data-tenant="${tenantId}" data-project="${projectId}" data-color="${colorHex}" data-template="${template}" data-agent="${agentName}" data-avatar="${avatar}" defer></script>`;

  const wordpress = `<!-- WordPress: Appearance → Theme File Editor → footer.php before </body>, or use a Custom HTML block -->
${webComponent}`;

  const shopify = `{%- comment -%} Shopify: Online Store → Themes → Edit code → theme.liquid before </body> {%- endcomment -%}
<script src="${widgetSrc}" data-tenant="${tenantId}" data-project="${projectId}" data-color="${colorHex}" data-template="${template}" data-agent="${agentName}" data-avatar="${avatar}" defer></script>`;

  return { iframe, webComponent, wordpress, shopify };
}

export type EmbedCodeTab = 'iframe' | 'webComponent' | 'wordpress' | 'shopify';

export const EMBED_CODE_TABS: { id: EmbedCodeTab; label: string; hint: string }[] = [
  { id: 'iframe', label: 'Iframe', hint: 'Embed a fixed chat window anywhere on the page.' },
  { id: 'webComponent', label: 'Floating widget', hint: 'Single script tag — chat bubble in the bottom-right corner.' },
  { id: 'wordpress', label: 'WordPress', hint: 'Paste in footer.php or a Custom HTML block (Appearance → Widgets).' },
  { id: 'shopify', label: 'Shopify (Liquid)', hint: 'Paste in theme.liquid before </body> (Online Store → Themes → Edit code).' },
];
