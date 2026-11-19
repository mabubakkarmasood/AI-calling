export type FaqItem = { q: string; a: string };

export const featureFaqsBySlug: Record<string, FaqItem[]> = {
  'ai-voice-calling': [
    {
      q: 'Which telephony providers work with AI Voice Calling?',
      a: 'Advancall integrates with Twilio voice out of the box. Connect your numbers, configure inbound/outbound trunks, and route calls to AI agents or human queues from the dashboard.',
    },
    {
      q: 'Can callers interrupt the AI (barge-in)?',
      a: 'Yes. Low-latency turn detection supports natural barge-in so customers can speak over the agent when they need to, similar to a human conversation.',
    },
    {
      q: 'Are calls recorded and transcribed?',
      a: 'Calls can be recorded and transcribed per your policy. Transcripts, outcomes, and metadata feed analytics, QA, and handoff workflows.',
    },
    {
      q: 'How do we hand off to a live agent?',
      a: 'Define escalation rules by intent, sentiment, or keyword. The full transcript and customer context transfer so agents continue without repeating questions.',
    },
    {
      q: 'Can we use different voices and scripts per campaign?',
      a: 'Yes. Set personas, scripts, disclaimers, and languages per agent or campaign while keeping compliance text consistent where required.',
    },
  ],
  campaigns: [
    {
      q: 'Which channels can a single campaign use?',
      a: 'Run coordinated outreach across voice, WhatsApp, SMS, and email from one campaign workspace with shared audiences and reporting.',
    },
    {
      q: 'How do audiences and suppression lists work?',
      a: 'Import or sync lists, apply segmentation filters, and maintain suppression rules so opted-out or recently contacted contacts are skipped automatically.',
    },
    {
      q: 'Can we schedule sends and throttle volume?',
      a: 'Yes. Schedule start times, spread sends across business hours, and set per-channel throttling to protect deliverability and agent capacity.',
    },
    {
      q: 'Do you support A/B message variants?',
      a: 'Test subject lines, scripts, or templates and compare delivery, response, and conversion metrics in campaign reports.',
    },
    {
      q: 'Can I pause or resume a live campaign?',
      a: 'Operators can pause, resume, or adjust cadences without losing progress. Audit logs record who changed what and when.',
    },
  ],
  'automated-follow-ups': [
    {
      q: 'What triggers a follow-up sequence?',
      a: 'Use time-based rules (no reply in 24 hours) or event-based triggers (missed call, form submit, deal stage change) to start a cadence.',
    },
    {
      q: 'Can follow-ups switch channels automatically?',
      a: 'Yes. Configure fallback paths—for example voice first, then WhatsApp, then email—until the lead responds or opts out.',
    },
    {
      q: 'What stops a cadence when a human takes over?',
      a: 'Stop rules cancel pending steps when an agent claims the conversation, a meeting is booked, or a CRM status changes.',
    },
    {
      q: 'Are quiet hours and time zones respected?',
      a: 'Cadences honor business hours and contact time zones so messages and calls do not fire outside allowed windows.',
    },
    {
      q: 'Is there an audit trail for compliance?',
      a: 'Every automated touch is logged with channel, timestamp, and outcome for review and regulatory needs.',
    },
  ],
  'feeling-detection': [
    {
      q: 'Does sentiment work on both voice and chat?',
      a: 'Feeling Detection analyzes live voice and text conversations, updating sentiment signals as the dialogue progresses.',
    },
    {
      q: 'Can supervisors get alerts on frustration?',
      a: 'Set thresholds for frustration, urgency, or negative trend lines. Alerts can notify supervisors or trigger escalation workflows.',
    },
    {
      q: 'Do agents see coaching tips in real time?',
      a: 'When sentiment drops, agents can receive suggested tone adjustments or talking points based on your playbooks.',
    },
    {
      q: 'Is sentiment available after the call ends?',
      a: 'Post-conversation summaries include overall sentiment, key moments, and trend charts for QA and coaching.',
    },
    {
      q: 'Who can view sentiment data?',
      a: 'Role-based visibility limits live widgets and historical reports to the teams that need them.',
    },
  ],
  'analytics-dashboards': [
    {
      q: 'What metrics are available out of the box?',
      a: 'Track call volume, answer rates, handle time, chat sessions, campaign delivery, conversions, and agent performance with prebuilt views.',
    },
    {
      q: 'Can I filter dashboards by team or channel?',
      a: 'Slice data by date range, project, channel, team, agent, and outcome to match ops reviews or executive reporting.',
    },
    {
      q: 'Is data real time or batch only?',
      a: 'Operational dashboards update in near real time; historical views support longer ranges for trend analysis.',
    },
    {
      q: 'Can we export data to BI tools?',
      a: 'Export CSV from the UI or use API access to pull metrics into your warehouse or BI stack.',
    },
    {
      q: 'Are dashboard layouts customizable?',
      a: 'Save filters and use templates tuned for support, sales, and leadership. Enterprise plans can add custom widgets.',
    },
  ],
  'whatsapp-chat': [
    {
      q: 'Do you support WhatsApp Business API templates?',
      a: 'Yes. Send approved template messages for outbound notifications and handle free-form session messages within Meta’s windows.',
    },
    {
      q: 'Can the AI understand images and documents?',
      a: 'Inbound media can be processed for product lookup, support triage, and catalog matching when vision features are enabled.',
    },
    {
      q: 'How are conversations assigned to agents?',
      a: 'Use routing rules, queues, and assignment in the inbox so human agents pick up when AI escalates or when you run hybrid mode.',
    },
    {
      q: 'Is catalog search tied to live products?',
      a: 'When catalog sync is enabled, agents answer with current prices, offers, and SKUs from your admin panel.',
    },
    {
      q: 'How is opt-in tracked?',
      a: 'Advancall helps you record customer opt-in status and respect WhatsApp commerce and messaging policies.',
    },
  ],
  'fast-chatbot-setup': [
    {
      q: 'How long does it take to embed chat on our site?',
      a: 'Most teams publish a branded widget in about two minutes: connect knowledge, choose a persona, copy the embed snippet, and preview.',
    },
    {
      q: 'Can we match our brand colors?',
      a: 'Customize theme colors, placement, launcher icon, and welcome message without editing raw CSS.',
    },
    {
      q: 'Does the widget work on mobile?',
      a: 'The embed is responsive and touch-friendly for mobile browsers and common CMS layouts.',
    },
    {
      q: 'Can we test before going live?',
      a: 'Use preview mode to chat with the bot on a staging URL or internal page before switching production traffic.',
    },
    {
      q: 'Is consent text supported for GDPR?',
      a: 'Add disclosure and consent copy in the widget flow to align with your privacy program.',
    },
  ],
  'chat-projects': [
    {
      q: 'What is isolated in each chat project?',
      a: 'Each project has its own agents, knowledge, catalogs, embed keys, settings, and analytics without cross-contaminating other brands.',
    },
    {
      q: 'Can agencies manage many client projects?',
      a: 'Yes. Switch projects in admin, assign team permissions per client, and bill usage separately where needed.',
    },
    {
      q: 'How do I clone a project for a pilot?',
      a: 'Duplicate an existing project to copy baseline settings, then adjust knowledge and branding for a safe pilot.',
    },
    {
      q: 'Are embed keys unique per project?',
      a: 'Each project receives dedicated embed credentials so traffic and data stay scoped correctly.',
    },
    {
      q: 'Can usage quotas apply per project?',
      a: 'Allocate minutes, messages, or seats per project for chargeback and capacity planning.',
    },
  ],
  'tenant-based-projects': [
    {
      q: 'How is tenant data isolated?',
      a: 'Tenants have hard boundaries for users, credentials, conversations, and billing so one organization cannot access another’s data.',
    },
    {
      q: 'Can resellers white-label the platform?',
      a: 'Multi-tenant mode supports per-tenant branding, domains, and admin delegation for reseller and franchise models.',
    },
    {
      q: 'Do tenants get their own API keys?',
      a: 'Yes. API keys and webhooks can be scoped per tenant for integrations and automation.',
    },
    {
      q: 'Is SSO available per tenant?',
      a: 'Enterprise plans support SSO configuration per tenant for centralized identity management.',
    },
    {
      q: 'Can corporate admins oversee all tenants?',
      a: 'Central admin roles can monitor usage and policy compliance while day-to-day ops stay tenant-local.',
    },
  ],
  'per-project-catalogs': [
    {
      q: 'How do we import products?',
      a: 'Use CSV upload, catalog API sync, or admin panel updates. Each project can attach its own catalog.',
    },
    {
      q: 'Do agents search by image on voice and chat?',
      a: 'When vision is enabled, customer photos can be matched to catalog SKUs with live price and availability.',
    },
    {
      q: 'Are variants and attributes supported?',
      a: 'Catalogs support variants, attributes, stock flags, and promotional pricing fields agents reference in replies.',
    },
    {
      q: 'How often does catalog sync run?',
      a: 'Configure sync schedules and check health via sync status endpoints so agents always see current offers.',
    },
    {
      q: 'Can we version catalog changes?',
      a: 'Versioning and webhooks help you track what changed and when for rollback or audit.',
    },
  ],
  'knowledge-base': [
    {
      q: 'What file types can we upload?',
      a: 'Ingest PDFs, plain text, and web pages. Content is chunked and indexed for retrieval-augmented answers.',
    },
    {
      q: 'How do agents cite sources?',
      a: 'Responses can include snippets from approved documents so agents and reviewers see which source was used.',
    },
    {
      q: 'How fast do updates propagate?',
      a: 'Re-index runs after uploads or edits so voice, chat, and WhatsApp agents pick up new policies quickly.',
    },
    {
      q: 'Can we restrict who edits KB content?',
      a: 'Role-based access controls limit who can publish or delete knowledge per project.',
    },
    {
      q: 'Does KB support multiple languages?',
      a: 'Store documents in multiple languages; agents respond using the language configured for each project.',
    },
  ],
  'email-automation': [
    {
      q: 'Can email run in the same workflow as calls?',
      a: 'Yes. Email steps sit on the same contact timeline as voice, WhatsApp, and chat for unified nurture flows.',
    },
    {
      q: 'How is personalization handled?',
      a: 'Use tokens for name, company, and custom fields from your CRM or list import in templates and sequences.',
    },
    {
      q: 'What about bounces and unsubscribes?',
      a: 'Bounces and unsubscribe events update contact status so future campaigns respect deliverability rules.',
    },
    {
      q: 'Do you provide SPF and DKIM guidance?',
      a: 'Setup wizards document DNS records to improve inbox placement when sending from your domain.',
    },
    {
      q: 'Can send volume be throttled?',
      a: 'Throttle sends to protect reputation and align with provider limits during large broadcasts.',
    },
  ],
  'custom-smtp': [
    {
      q: 'Why use Custom SMTP instead of default sending?',
      a: 'Route mail through your approved relay to keep domain reputation, compliance, and logging on infrastructure you control.',
    },
    {
      q: 'How are SMTP credentials stored?',
      a: 'Credentials are encrypted in the vault and never exposed in the client. Connection health checks run periodically.',
    },
    {
      q: 'Can we test before production sends?',
      a: 'Send test messages to verify authentication, TLS, and From-address alignment before enabling campaigns.',
    },
    {
      q: 'Is there a fallback if SMTP fails?',
      a: 'Optional fallback providers can deliver mail if the primary relay is unreachable, based on your configuration.',
    },
    {
      q: 'Can each project use a different sender?',
      a: 'Per-project sender profiles let multi-brand teams send from the correct domain and display name.',
    },
  ],
  'usage-tracking': [
    {
      q: 'Which modules are metered?',
      a: 'Track voice minutes, WhatsApp sessions, chat messages, email sends, and AI token usage with module-level rollups.',
    },
    {
      q: 'How granular is reporting?',
      a: 'View daily and monthly totals by tenant, project, and module. Export CSV for finance and client billing.',
    },
    {
      q: 'Can we alert before limits are hit?',
      a: 'Configure thresholds and webhooks so admins receive warnings before hard caps stop traffic.',
    },
    {
      q: 'Does API usage appear separately?',
      a: 'API call metrics can be included for teams integrating catalog sync and webhooks at scale.',
    },
    {
      q: 'How long is usage history retained?',
      a: 'Retention follows your plan; enterprise options extend history for forecasting and audits.',
    },
  ],
  'remaining-quotas': [
    {
      q: 'Where do users see remaining quotas?',
      a: 'Live counters appear in the dashboard for minutes, messages, seats, and related limits on your plan.',
    },
    {
      q: 'Can quotas differ by tenant or project?',
      a: 'Admins allocate allowances across tenants and projects for reseller and departmental chargeback models.',
    },
    {
      q: 'What happens when a quota is exhausted?',
      a: 'Configure hard stops or soft caps with grace periods. Upgrade prompts guide self-serve teams to add capacity.',
    },
    {
      q: 'Do you notify admins before 100%?',
      a: 'Email alerts at configurable percentages (e.g. 80% and 100%) help avoid surprise cutoffs.',
    },
    {
      q: 'Is overage history available?',
      a: 'Historical logs show when limits were exceeded and any admin overrides applied.',
    },
  ],
  'billing-subscriptions': [
    {
      q: 'How do plan upgrades and downgrades work?',
      a: 'Changes prorate automatically where applicable. Invoice line items reflect the adjustment period clearly.',
    },
    {
      q: 'Where can customers manage payment methods?',
      a: 'The billing portal lets authorized users update cards, view invoices, and download PDF receipts.',
    },
    {
      q: 'Is usage combined with subscription on one invoice?',
      a: 'Subscription fees and metered usage can appear on unified invoices with tax-ready detail.',
    },
    {
      q: 'Who can access billing in the admin?',
      a: 'Role-based billing access limits sensitive financial screens to finance and admin roles.',
    },
    {
      q: 'Do you support enterprise contracts?',
      a: 'Custom contracts, manual credits, and PO billing are available on enterprise plans.',
    },
  ],
  'conversation-analytics': [
    {
      q: 'What can we search in transcripts?',
      a: 'Search keywords, intents, topics, and outcomes across voice and chat transcripts with filters by date and team.',
    },
    {
      q: 'How are topics and intents tagged?',
      a: 'Models tag conversations automatically; you can refine labels and build funnels by conversation stage.',
    },
    {
      q: 'Can QA teams sample calls efficiently?',
      a: 'Save searches and coachable moment clips to focus reviewers on high-impact interactions.',
    },
    {
      q: 'Is PII handled in analytics?',
      a: 'Redaction options limit sensitive fields in exports and shared reports according to policy.',
    },
    {
      q: 'Can insights feed script improvements?',
      a: 'Export findings to update playbooks, knowledge base articles, and campaign messaging based on real dialog.',
    },
  ],
  'lightgbm-insights': [
    {
      q: 'What does LightGBM scoring predict?',
      a: 'Train models on your outcomes to score lead intent, churn risk, or upsell readiness from call and chat features.',
    },
    {
      q: 'How often are models refreshed?',
      a: 'Set refresh schedules as new labeled data arrives. Holdout metrics show accuracy before scores go live.',
    },
    {
      q: 'Can reps see why a lead scored high?',
      a: 'Explain views highlight top contributing factors per score for transparency and coaching.',
    },
    {
      q: 'Do scores sync to our CRM?',
      a: 'Push scores and thresholds into CRM fields or workflows to prioritize outreach automatically.',
    },
    {
      q: 'Is there a governance review mode?',
      a: 'Review mode lets data teams validate models and thresholds before scores drive customer-facing actions.',
    },
  ],
};

export function getFeatureFaqs(slug: string): FaqItem[] {
  return featureFaqsBySlug[slug] ?? [];
}
