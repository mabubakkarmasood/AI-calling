import type { LucideIcon } from 'lucide-react';
import {
  BarChart3,
  Bot,
  CalendarDays,
  Database,
  HeartPulse,
  Mail,
  MessageCircle,
  MessagesSquare,
  PackageOpen,
  PhoneCall,
  Rocket,
  Settings2,
  Sparkles,
  Users,
  WalletCards,
} from 'lucide-react';

export type PlatformFeature = {
  slug: string;
  title: string;
  tagline: string;
  icon: LucideIcon;
  accentColor: string;
  overview: string;
  /** Optional short lines under the hero tagline */
  heroPoints?: string[];
  highlights: string[];
  useCases: { title: string; body: string }[];
  includes: string[];
};

export const platformFeatures: PlatformFeature[] = [
  {
    slug: 'ai-voice-calling',
    title: 'AI Voice Calling',
    tagline: 'Natural, human-like AI calls',
    heroPoints: [
      'Inbound and outbound agents with low-latency voice and barge-in',
      'Personas, scripts, and compliance disclaimers you control',
      'Recordings, transcripts, and handoff to humans with full context',
    ],
    icon: PhoneCall,
    accentColor: '#6558ff',
    overview:
      'Deploy inbound and outbound voice agents that sound natural, follow your scripts, and adapt in real time. Advancall connects to your telephony stack so every call is logged, transcribed, and routed to the right workflow.',
    highlights: [
      'Low-latency voice with barge-in and turn detection',
      'Custom personas, scripts, and compliance disclaimers',
      'Call recording, transcripts, and outcome tagging',
      'Handoff to human agents with full context',
    ],
    useCases: [
      { title: 'Sales outreach', body: 'Qualify leads and book meetings without adding headcount.' },
      { title: 'Support lines', body: 'Answer tier-1 questions and escalate when needed.' },
      { title: 'Reminders', body: 'Appointment and payment reminders at scale.' },
    ],
    includes: ['Twilio voice integration', 'Multi-language voices', 'Real-time supervisor view', 'Usage-based minutes'],
  },
  {
    slug: 'campaigns',
    title: 'Campaigns',
    tagline: 'Multi-channel outreach',
    heroPoints: [
      'Voice, WhatsApp, email, and SMS from one campaign workspace',
      'Audience lists, schedules, and per-channel templates',
      'Delivery, responses, and conversions in one dashboard',
    ],
    icon: Rocket,
    accentColor: '#39a5f8',
    overview:
      'Launch coordinated campaigns across voice, WhatsApp, email, and chat from one place. Define audiences, schedules, and success metrics so teams can iterate quickly.',
    highlights: [
      'Audience lists and suppression rules',
      'Scheduled and triggered sends',
      'Per-channel templates and throttling',
      'Campaign-level reporting',
    ],
    useCases: [
      { title: 'Product launches', body: 'Notify customers across channels with one workflow.' },
      { title: 'Re-engagement', body: 'Win back dormant accounts with timed sequences.' },
      { title: 'Event invites', body: 'Drive registrations with voice + WhatsApp nudges.' },
    ],
    includes: ['List import & segmentation', 'A/B message variants', 'Pause/resume controls', 'Exportable results'],
  },
  {
    slug: 'automated-follow-ups',
    title: 'Automated Follow-ups',
    tagline: 'Never miss a lead',
    icon: CalendarDays,
    accentColor: '#5279ff',
    overview:
      'Set rules that automatically follow up when a lead goes quiet, misses a call, or hits a milestone. Follow-ups respect business hours, time zones, and opt-out preferences.',
    highlights: [
      'Time-based and event-based triggers',
      'Channel fallback (call → WhatsApp → email)',
      'Stop rules when a human takes over',
      'Audit trail for every touch',
    ],
    useCases: [
      { title: 'Inbound forms', body: 'Instant callback or message after form submit.' },
      { title: 'Pipeline hygiene', body: 'Nudge stale opportunities on a cadence.' },
      { title: 'Onboarding', body: 'Guide new users through setup steps.' },
    ],
    includes: ['Visual cadence builder', 'CRM sync hooks', 'Quiet hours', 'Compliance logging'],
  },
  {
    slug: 'feeling-detection',
    title: 'Feeling Detection',
    tagline: 'Understand customer sentiment',
    heroPoints: [
      'Live sentiment on voice and chat with trend lines per conversation',
      'Alerts when frustration or urgency crosses your thresholds',
      'Agent tips and post-call summaries for QA and coaching',
    ],
    icon: HeartPulse,
    accentColor: '#ff7b68',
    overview:
      'Detect frustration, urgency, and satisfaction during live conversations. Supervisors get alerts and agents can adjust tone or escalate before issues grow.',
    highlights: [
      'Sentiment signals on voice and text',
      'Trend lines across a conversation',
      'Threshold-based alerts',
      'Post-call sentiment summary',
    ],
    useCases: [
      { title: 'Support QA', body: 'Flag calls that need review or coaching.' },
      { title: 'Retention', body: 'Escalate unhappy customers to specialists.' },
      { title: 'Sales coaching', body: 'See which pitches land best emotionally.' },
    ],
    includes: ['Live dashboard widgets', 'Webhook alerts', 'Historical sentiment reports', 'Role-based visibility'],
  },
  {
    slug: 'analytics-dashboards',
    title: 'Analytics Dashboards',
    tagline: 'Track performance',
    icon: BarChart3,
    accentColor: '#2b9fca',
    overview:
      'Monitor calls, chats, campaigns, and agent performance in dashboards built for operators and executives. Filter by date, team, channel, and outcome.',
    highlights: [
      'Real-time and historical views',
      'Conversion and handle-time metrics',
      'Team and agent leaderboards',
      'Export to CSV',
    ],
    useCases: [
      { title: 'Ops reviews', body: 'Daily standups backed by live numbers.' },
      { title: 'Executive reporting', body: 'High-level KPIs without spreadsheet work.' },
      { title: 'Capacity planning', body: 'See peak hours and staffing needs.' },
    ],
    includes: ['Prebuilt dashboard templates', 'Custom date ranges', 'Saved filters', 'API access for BI tools'],
  },
  {
    slug: 'whatsapp-chat',
    title: 'WhatsApp Chat',
    tagline: 'Text, audio, image & documents',
    icon: MessageCircle,
    accentColor: '#27b86c',
    overview:
      'Run WhatsApp Business conversations with AI agents that handle catalog questions, media, and handoffs. Keep threads organized per customer and per project.',
    highlights: [
      'Template and session message support',
      'Image and document understanding',
      'Catalog and product lookup',
      'Agent inbox with assignment',
    ],
    useCases: [
      { title: 'E-commerce', body: 'Answer product questions from photos customers send.' },
      { title: 'Order updates', body: 'Proactive shipping and delivery messages.' },
      { title: 'Support', body: 'Resolve issues without forcing a phone call.' },
    ],
    includes: ['WhatsApp Business API ready', 'Media storage policies', 'Opt-in tracking', 'Multi-agent routing'],
  },
  {
    slug: 'fast-chatbot-setup',
    title: 'Fast Chatbot Setup',
    tagline: 'Launch on website in 2 min',
    icon: Bot,
    accentColor: '#28b894',
    overview:
      'Embed a branded chat widget on any site with a short setup flow. Connect knowledge, pick an agent persona, and go live without engineering tickets.',
    highlights: [
      'Copy-paste embed snippet',
      'Theme colors and placement controls',
      'Preview before publish',
      'Mobile-friendly widget',
    ],
    useCases: [
      { title: 'Marketing sites', body: 'Capture and qualify visitors instantly.' },
      { title: 'Help centers', body: 'Deflect tickets with guided answers.' },
      { title: 'Landing pages', body: 'Offer live chat on campaign pages.' },
    ],
    includes: ['Custom domains allowed', 'GDPR-friendly consent text', 'Rate limiting', 'Version history'],
  },
  {
    slug: 'chat-projects',
    title: 'Chat Projects',
    tagline: 'Independent projects',
    icon: MessagesSquare,
    accentColor: '#4c79ff',
    overview:
      'Separate chat experiences by brand, product line, or client. Each project has its own agents, knowledge, catalogs, and analytics.',
    highlights: [
      'Isolated settings per project',
      'Dedicated embed keys',
      'Project-scoped reporting',
      'Clone projects for faster rollout',
    ],
    useCases: [
      { title: 'Agencies', body: 'One workspace, many client bots.' },
      { title: 'Multi-brand', body: 'Keep voice and tone distinct per brand.' },
      { title: 'Pilot programs', body: 'Test new flows without touching production.' },
    ],
    includes: ['Project switcher in admin', 'Role permissions per project', 'Backup & restore', 'Usage quotas per project'],
  },
  {
    slug: 'tenant-based-projects',
    title: 'Tenant-Based Projects',
    tagline: 'Multi-tenant support',
    icon: Users,
    accentColor: '#8d66ff',
    overview:
      'Serve multiple organizations from one platform with strict tenant isolation. Billing, users, and data stay separated while you operate efficiently.',
    highlights: [
      'Hard tenant boundaries',
      'Per-tenant branding options',
      'Central admin for resellers',
      'Tenant-level API keys',
    ],
    useCases: [
      { title: 'SaaS resellers', body: 'White-label Advancall for your customers.' },
      { title: 'Enterprises', body: 'Separate divisions with shared governance.' },
      { title: 'Franchises', body: 'Local autonomy with corporate oversight.' },
    ],
    includes: ['SSO per tenant (enterprise)', 'Audit logs', 'Data residency options', 'Custom contracts'],
  },
  {
    slug: 'per-project-catalogs',
    title: 'Per-Project Catalogs',
    tagline: 'Unique product catalogs',
    icon: PackageOpen,
    accentColor: '#f08a3b',
    overview:
      'Attach product catalogs to each project so agents recommend the right SKUs, prices, and availability during chat and voice sessions.',
    highlights: [
      'CSV and API catalog import',
      'Search by attributes and images',
      'Stock and price fields',
      'Sync schedules',
    ],
    useCases: [
      { title: 'Retail', body: 'Guide shoppers to in-stock items.' },
      { title: 'B2B quotes', body: 'Pull configured products into conversations.' },
      { title: 'Services', body: 'Package tiers and add-ons in one catalog.' },
    ],
    includes: ['Variant support', 'Image hosting', 'Catalog versioning', 'Webhook sync'],
  },
  {
    slug: 'knowledge-base',
    title: 'Knowledge Base',
    tagline: 'Project-specific KB and content',
    icon: Database,
    accentColor: '#8458ff',
    overview:
      'Ground every agent in documents, FAQs, and policies with retrieval-augmented generation. Update content once and all channels stay aligned.',
    highlights: [
      'PDF, web, and text ingestion',
      'Chunking and relevance tuning',
      'Citation snippets for agents',
      'Freshness indicators',
    ],
    useCases: [
      { title: 'Policy-heavy industries', body: 'Accurate answers from approved docs only.' },
      { title: 'HR & IT', body: 'Internal help desks with controlled sources.' },
      { title: 'Sales enablement', body: 'Battlecards and specs on demand.' },
    ],
    includes: ['Access controls', 'Re-index on upload', 'Multi-language docs', 'Conflict detection'],
  },
  {
    slug: 'email-automation',
    title: 'Email Automation',
    tagline: 'Bulk email campaigns',
    icon: Mail,
    accentColor: '#6c68ff',
    overview:
      'Send personalized email sequences alongside voice and chat. Track opens, clicks, and replies in the same timeline as your other channels.',
    highlights: [
      'Drag-and-drop sequences',
      'Personalization tokens',
      'Bounce and unsubscribe handling',
      'Unified contact timeline',
    ],
    useCases: [
      { title: 'Lead nurture', body: 'Email drips after a call or chat.' },
      { title: 'Newsletters', body: 'Segmented product updates.' },
      { title: 'Transactional', body: 'Receipts and alerts with brand templates.' },
    ],
    includes: ['Template library', 'SPF/DKIM guidance', 'Send throttling', 'Deliverability dashboard'],
  },
  {
    slug: 'custom-smtp',
    title: 'Custom SMTP',
    tagline: 'Use your own mail server',
    icon: Settings2,
    accentColor: '#4083ef',
    overview:
      'Connect your SMTP provider or on-prem mail relay so outbound email matches your domain reputation and compliance requirements.',
    highlights: [
      'SMTP credentials vault',
      'Test send before production',
      'Fallback provider option',
      'Per-project sender profiles',
    ],
    useCases: [
      { title: 'Regulated mail', body: 'Keep mail on approved infrastructure.' },
      { title: 'Brand domains', body: 'Send from your own From: addresses.' },
      { title: 'High volume', body: 'Leverage existing deliverability setup.' },
    ],
    includes: ['TLS enforcement', 'Connection health checks', 'Error logging', 'Rotation support'],
  },
  {
    slug: 'usage-tracking',
    title: 'Usage Tracking',
    tagline: 'Monitor usage by module',
    icon: BarChart3,
    accentColor: '#9c62ef',
    overview:
      'See consumption by minutes, messages, emails, and AI tokens across modules. Finance and ops teams get one source of truth.',
    highlights: [
      'Module-level meters',
      'Daily and monthly rollups',
      'Alerts before limits',
      'Export for finance',
    ],
    useCases: [
      { title: 'Cost control', body: 'Catch spikes early.' },
      { title: 'Client billing', body: 'Pass through usage to customers.' },
      { title: 'Planning', body: 'Forecast renewals with trend data.' },
    ],
    includes: ['API usage metrics', 'Retention policies', 'CSV export', 'Webhook thresholds'],
  },
  {
    slug: 'remaining-quotas',
    title: 'Remaining Quotas',
    tagline: 'See limits in real time',
    icon: WalletCards,
    accentColor: '#f06a5d',
    overview:
      'Display remaining allowances for voice minutes, WhatsApp sessions, and seats directly in the dashboard so teams never hit silent cutoffs.',
    highlights: [
      'Live quota counters',
      'Per-tenant and per-project views',
      'Upgrade prompts in-product',
      'Grace period settings',
    ],
    useCases: [
      { title: 'Self-serve teams', body: 'Know when to upgrade without support tickets.' },
      { title: 'Admins', body: 'Allocate quotas across departments.' },
      { title: 'Resellers', body: 'Show end customers their package limits.' },
    ],
    includes: ['Email alerts at 80/100%', 'Hard vs soft caps', 'Historical overage log', 'Admin overrides'],
  },
  {
    slug: 'billing-subscriptions',
    title: 'Billing & Subscriptions',
    tagline: 'Transparent billing records',
    icon: WalletCards,
    accentColor: '#3b75d9',
    overview:
      'Manage plans, invoices, and payment methods in one place. Subscription changes prorate automatically and history stays auditable.',
    highlights: [
      'Plan upgrades and downgrades',
      'Invoice PDFs and receipts',
      'Payment method vault',
      'Tax-ready line items',
    ],
    useCases: [
      { title: 'Growing teams', body: 'Move from starter to growth without friction.' },
      { title: 'Finance review', body: 'Download records for accounting.' },
      { title: 'Enterprise', body: 'Custom contracts with manual adjustments.' },
    ],
    includes: ['Stripe integration', 'Billing portal link', 'Usage + subscription mix', 'Role-based billing access'],
  },
  {
    slug: 'conversation-analytics',
    title: 'Conversation Analytics',
    tagline: 'Deep chat and call insights',
    icon: BarChart3,
    accentColor: '#2daf81',
    overview:
      'Analyze transcripts for topics, intents, and outcomes. Discover why conversations succeed or fail and feed improvements back into scripts and KB.',
    highlights: [
      'Topic and intent tagging',
      'Funnel by conversation stage',
      'Search across transcripts',
      'Coachable moment clips',
    ],
    useCases: [
      { title: 'Quality programs', body: 'Sample and score interactions.' },
      { title: 'Product insights', body: 'Hear feature requests at scale.' },
      { title: 'Compliance', body: 'Prove required disclosures were read.' },
    ],
    includes: ['PII redaction options', 'Saved searches', 'Shareable reports', 'API export'],
  },
  {
    slug: 'lightgbm-insights',
    title: 'LightGBM Insights',
    tagline: 'Predictive modeling & scoring',
    icon: Sparkles,
    accentColor: '#4e85ea',
    overview:
      'Score leads and conversations with machine learning models trained on your outcomes. Prioritize who to call next and which offers to present.',
    highlights: [
      'Lead scoring from call/chat features',
      'Model refresh schedules',
      'Explain top factors per score',
      'Push scores to CRM',
    ],
    useCases: [
      { title: 'Sales prioritization', body: 'Focus reps on high-intent leads.' },
      { title: 'Churn prevention', body: 'Flag accounts likely to cancel.' },
      { title: 'Upsell', body: 'Target customers ready for expansion.' },
    ],
    includes: ['Training data export', 'Holdout evaluation metrics', 'Score thresholds in workflows', 'Governance review mode'],
  },
];

export function getPlatformFeatureBySlug(slug: string | undefined): PlatformFeature | undefined {
  if (!slug) return undefined;
  return platformFeatures.find((f) => f.slug === slug);
}

export const platformFeatureSlugs = new Set(platformFeatures.map((f) => f.slug));
