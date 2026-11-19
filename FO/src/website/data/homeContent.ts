export const notices = [
  { id: '1', text: 'Connect Advancall to your favorite LLMs and CRM tools — deploy voice AI in minutes' },
  { id: '2', text: 'New — WhatsApp AI shopping assistant now live' },
  { id: '3', text: 'Enterprise tier — unlimited concurrent AI calls' },
];

export const navLinks = [
  { label: 'Features', href: '#platform-features' },
  { label: 'Integrations', href: '#native-integrations' },
  { label: 'Pricing', href: '#pricing' },
] as const;

export const aboutNavHref = {
  main: '/about',
  v5: '/about',
} as const;

export const contactNavHref = {
  main: '/contact',
  v5: '/contact',
} as const;

export const headerPhone = '1-800 715 1134';

export type FooterSocialIcon = 'linkedin' | 'instagram' | 'x' | 'facebook' | 'medium';

export const footerSocialLinks: { label: string; href: string; icon: FooterSocialIcon }[] = [
  { label: 'LinkedIn', href: 'https://www.linkedin.com/', icon: 'linkedin' },
  { label: 'Instagram', href: 'https://www.instagram.com/', icon: 'instagram' },
  { label: 'X', href: 'https://x.com/', icon: 'x' },
  { label: 'Facebook', href: 'https://www.facebook.com/', icon: 'facebook' },
  { label: 'Medium', href: 'https://medium.com/', icon: 'medium' },
];

/** Hero strip cards — reference-style glass tiles */
export const heroHighlights = [
  { id: 'calls', title: 'Global AI Calls', subtitle: 'Voice agents across every timezone', icon: 'globe' },
  { id: 'whatsapp', title: 'WhatsApp Commerce', subtitle: 'Photo search to product cards', icon: 'message' },
  { id: 'campaigns', title: 'Smart Campaigns', subtitle: 'Automated outreach at scale', icon: 'megaphone' },
  { id: 'analytics', title: 'Live Analytics', subtitle: 'Real-time performance insights', icon: 'chart' },
];

export type CompanyLogo = {
  name: string;
  src: string;
};

export const companyLogos: CompanyLogo[] = [
  { name: 'Microsoft', src: '/website/partners/microsoft.svg' },
  { name: 'Google', src: '/website/partners/google.svg' },
  { name: 'Amazon', src: '/website/partners/amazon.svg' },
  { name: 'Salesforce', src: '/website/partners/salesforce.svg' },
  { name: 'IBM', src: '/website/partners/ibm.svg' },
  { name: 'Cisco', src: '/website/partners/cisco.svg' },
  { name: 'Dell', src: '/website/partners/dell.svg' },
  { name: 'Intel', src: '/website/partners/intel.svg' },
  { name: 'Oracle', src: '/website/partners/oracle.svg' },
  { name: 'SAP', src: '/website/partners/sap.svg' },
];

export const features = [
  { id: 1, title: 'AI Outbound Calling', desc: 'Autonomous voice agents that dial, converse, and qualify leads 24/7.', icon: 'phone', category: 'Voice AI', highlight: '24/7' },
  { id: 2, title: 'Inbound AI Receptionist', desc: 'Answer every call instantly with natural, brand-aligned conversations.', icon: 'headphones', category: 'Voice AI', highlight: 'Instant' },
  { id: 3, title: 'WhatsApp Commerce', desc: 'Image search, catalog chat, and product cards inside WhatsApp.', icon: 'message', category: 'WhatsApp', highlight: 'Commerce' },
  { id: 4, title: 'Campaign Automation', desc: 'Launch multi-step outreach with smart scheduling and retry logic.', icon: 'megaphone', category: 'Outreach', highlight: 'Automated' },
  { id: 5, title: 'Knowledge Base RAG', desc: 'Ground every reply in your documents, policies, and product data.', icon: 'database', category: 'Intelligence', highlight: 'RAG' },
  { id: 6, title: 'CRM Integrations', desc: 'Sync leads and outcomes with Zoho, HubSpot, Salesforce, and more.', icon: 'plug', category: 'Connect', highlight: 'Sync' },
  { id: 7, title: 'Real-time Analytics', desc: 'Track calls, conversions, chat sessions, and agent performance live.', icon: 'chart', category: 'Insights', highlight: 'Live' },
  { id: 8, title: 'Multi-tenant SaaS', desc: 'Secure workspaces for teams, resellers, and enterprise deployments.', icon: 'shield', category: 'Enterprise', highlight: 'Secure' },
];

export const integrations = [
  'Meta WhatsApp', 'Google', 'Zoho', 'HubSpot', 'Salesforce', 'SendGrid',
];

export const mcpInputs = [
  { label: 'Phone Calls', icon: 'phone' as const },
  { label: 'WhatsApp', icon: 'message' as const },
  { label: 'Web Chat', icon: 'chat' as const },
  { label: 'Email', icon: 'mail' as const },
  { label: 'API / Webhooks', icon: 'webhook' as const },
];

export type McpOutputAgent = {
  label: string;
  avatar: string;
  color: string;
  photo?: string;
};

export const mcpOutputs: McpOutputAgent[] = [
  { label: 'Marketing Pro', avatar: 'MP', color: '#6366f1', photo: '/website/agents/marketing-pro.png' },
  { label: 'Cold Caller', avatar: 'CC', color: '#22c55e', photo: '/website/agents/cold-caller.png' },
  { label: 'Warm Outreach', avatar: 'WO', color: '#f97316', photo: '/website/agents/warm-outreach.png' },
  { label: 'Consultant', avatar: 'CN', color: '#eab308', photo: '/website/agents/consultant.png' },
  { label: 'Sales Ace', avatar: 'SA', color: '#ef4444', photo: '/website/agents/sales-ace.png' },
  { label: 'Executive Brief', avatar: 'EB', color: '#a855f7', photo: '/website/agents/executive-brief.png' },
  { label: 'Customer Support', avatar: 'CS', color: '#14b8a6', photo: '/website/agents/customer-support.png' },
  { label: 'Ecommerce Order Taker', avatar: 'EC', color: '#3b82f6', photo: '/website/agents/ecommerce-order-taker.png' },
];

export type NativeIntegration = {
  name: string;
  desc: string;
  color: string;
  logo: string;
};

export { nativeIntegrations } from './integrationsContent';

export const pricingPlans = [
  {
    id: 'starter',
    name: 'Starter',
    description: 'For small teams launching their first AI voice workflows.',
    monthlyPrice: '$99',
    yearlyPrice: '$79',
    cta: 'Start free trial',
    href: '/register',
    featured: false,
    features: [
      '1,000 AI minutes / month',
      '2 concurrent voice agents',
      'WhatsApp catalog chat',
      'Basic campaign automation',
      'Email support',
    ],
  },
  {
    id: 'growth',
    name: 'Growth',
    description: 'For scaling sales and support teams with high call volume.',
    monthlyPrice: '$299',
    yearlyPrice: '$239',
    cta: 'Get started',
    href: '/register',
    featured: true,
    features: [
      '10,000 AI minutes / month',
      '10 concurrent voice agents',
      'WhatsApp image search',
      'CRM sync (Zoho, HubSpot)',
      'Priority support',
    ],
  },
  {
    id: 'enterprise',
    name: 'Enterprise',
    description: 'For contact centers, resellers, and mission-critical deployments.',
    monthlyPrice: 'Custom',
    yearlyPrice: 'Custom',
    cta: 'Talk to sales',
    href: '#',
    featured: false,
    features: [
      'Unlimited concurrent agents',
      'Dedicated infrastructure options',
      'Salesforce + custom integrations',
      'SSO, audit logs, custom retention',
      '24/7 SLA & onboarding',
    ],
  },
];

export const reviews = [
  { name: 'Sarah M.', role: 'VP Sales, NovaRetail', quote: 'Advancall cut our lead response time from hours to seconds. The AI voice feels genuinely human.', rating: 5 },
  { name: 'James K.', role: 'Founder, ShopWise', quote: 'WhatsApp image search changed our e-commerce support. Customers send a photo and get exact products.', rating: 5 },
  { name: 'Aisha R.', role: 'Ops Director, CallBridge', quote: 'We scaled outbound campaigns 10x without hiring. Dashboard and billing are enterprise-grade.', rating: 5 },
  { name: 'David L.', role: 'CTO, TechFlow', quote: 'API-first design made integration painless. Glass-clear docs and webhooks that actually work.', rating: 5 },
];

export const faqs = [
  { q: 'What is Advancall?', a: 'Advancall is an enterprise AI calling and chat platform — outbound/inbound voice, WhatsApp commerce, campaigns, and CRM integrations in one SaaS product.' },
  { q: 'Do I need technical setup?', a: 'No. Connect Twilio, upload knowledge docs, and launch campaigns from the dashboard. API access is optional for advanced teams.' },
  { q: 'Is there a free trial?', a: 'Yes. Create an account and explore core features. Enterprise plans include dedicated onboarding and SLA.' },
  { q: 'Which channels are supported?', a: 'Phone (Twilio voice), WhatsApp Business API, embeddable web chat, and email campaigns.' },
  { q: 'How is data secured?', a: 'Tenant isolation, encrypted credentials, role-based access, and audit logs. Enterprise plans add custom retention policies.' },
];
