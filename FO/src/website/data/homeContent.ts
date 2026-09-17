export const notices = [
  { id: '1', text: 'Launch offer — 20% off annual plans for new customers' },
  { id: '2', text: 'New — WhatsApp AI shopping assistant now live' },
  { id: '3', text: 'Enterprise tier — unlimited concurrent AI calls' },
];

export const navLinks = [
  { label: 'Features', href: '#features' },
  { label: 'Integrations', href: '#integrations' },
  { label: 'Pricing', href: '#pricing' },
  { label: 'About', href: '#about' },
];

/** Hero strip cards — reference-style glass tiles */
export const heroHighlights = [
  { id: 'calls', title: 'Global AI Calls', subtitle: 'Voice agents across every timezone', icon: 'globe' },
  { id: 'whatsapp', title: 'WhatsApp Commerce', subtitle: 'Photo search to product cards', icon: 'message' },
  { id: 'campaigns', title: 'Smart Campaigns', subtitle: 'Automated outreach at scale', icon: 'megaphone' },
  { id: 'analytics', title: 'Live Analytics', subtitle: 'Real-time performance insights', icon: 'chart' },
];

export const companyLogos = [
  'TechFlow', 'NovaRetail', 'CallBridge', 'ShopWise', 'VoiceHub',
  'DataPulse', 'CloudNine', 'SmartDial', 'RetailAI', 'GlobalCom',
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
