export type DemoAgent = {
  id: string;
  name: string;
  role: string;
  color: string;
  photo: string;
  tagline: string;
  summary: string;
  highlights: string[];
  channels: string[];
  greeting: string;
  replies: string[];
  callPitch: string;
};

export const demoAgents: DemoAgent[] = [
  {
    id: 'marketing-pro',
    name: 'Marketing Pro',
    role: 'Lead generation',
    color: '#6366f1',
    photo: '/website/agents/marketing-pro.png',
    tagline: 'Turns interest into qualified pipeline',
    summary:
      'Marketing Pro owns the top of your funnel. It responds to campaign traffic instantly, qualifies intent with natural conversation, and routes hot leads to the right rep or books meetings automatically.',
    highlights: [
      'Captures and scores inbound leads from ads, landing pages, and forms',
      'Runs personalized nurture sequences across voice, chat, and email',
      'Books demos and syncs outcomes to HubSpot, Salesforce, or Zoho',
      'Hands off to Sales Ace when a prospect is ready to buy',
    ],
    channels: ['Voice', 'Web chat', 'Email', 'WhatsApp'],
    greeting:
      "Hi! I'm Marketing Pro. I capture campaign responses, qualify intent, and book meetings while your team sleeps.",
    replies: [
      'I personalize every touchpoint from ad click to booked demo — synced straight to HubSpot or Salesforce.',
      'Want a live walkthrough? Tell me your top funnel goal and I’ll show how I’d handle it.',
    ],
    callPitch: 'Hear how I pitch your product and book demos on a live outbound call.',
  },
  {
    id: 'cold-caller',
    name: 'Cold Caller',
    role: 'Outbound sales',
    color: '#22c55e',
    photo: '/website/agents/cold-caller.png',
    tagline: 'Opens doors at scale',
    summary:
      'Cold Caller is your always-on outbound specialist. It opens conversations with prospects who have never heard from you, handles early objections, and passes warmed leads to your human team.',
    highlights: [
      'Dials prospect lists with compliant retry and local presence rules',
      'Delivers your pitch naturally and adapts tone to each response',
      'Detects interest, objections, and opt-out requests in real time',
      'Logs every outcome and triggers follow-up workflows automatically',
    ],
    channels: ['Voice', 'SMS', 'Email'],
    greeting:
      "Cold Caller here — I dial prospects, handle objections, and warm them up before your reps jump in.",
    replies: [
      'I run multi-step cadences with smart retry windows and live sentiment detection.',
      'Ask me about local compliance, DNC lists, or how I hand off hot leads instantly.',
    ],
    callPitch: 'Experience a natural cold-call opener tailored to your ICP.',
  },
  {
    id: 'warm-outreach',
    name: 'Warm Outreach',
    role: 'Nurture & follow-up',
    color: '#f97316',
    photo: '/website/agents/warm-outreach.png',
    tagline: 'Never let a lead go cold',
    summary:
      'Warm Outreach keeps momentum alive after the first touch. It follows up after demos, revives stalled deals, and re-engages prospects who went quiet — on the channel they prefer.',
    highlights: [
      'Remembers prior calls, chats, and CRM notes for context-rich follow-ups',
      'Re-engages no-shows, ghosted proposals, and abandoned carts',
      'Switches between voice, WhatsApp, and email based on response patterns',
      'Escalates to a human when sentiment or deal size warrants it',
    ],
    channels: ['Voice', 'WhatsApp', 'Email', 'Web chat'],
    greeting:
      "I'm Warm Outreach — I re-engage stalled deals, follow up after demos, and keep conversations moving.",
    replies: [
      'I remember every prior touch, pick the right channel, and nudge at the perfect moment.',
      'Share a scenario — abandoned cart, no-show, or ghosted proposal — and I’ll show my playbook.',
    ],
    callPitch: 'Listen to a friendly follow-up call that revives a stalled opportunity.',
  },
  {
    id: 'consultant',
    name: 'Consultant',
    role: 'Expert guidance',
    color: '#eab308',
    photo: '/website/agents/consultant.png',
    tagline: 'Answers like your best advisor',
    summary:
      'Consultant acts like your most knowledgeable product advisor. It explains complex offerings, compares plans, and helps buyers choose the right solution — grounded in your knowledge base.',
    highlights: [
      'Answers technical and pricing questions from approved documentation',
      'Compares tiers, add-ons, and integrations without guesswork',
      'Guides evaluations for enterprise, SMB, and self-serve buyers',
      'Summarizes recommendations and next steps for your sales team',
    ],
    channels: ['Voice', 'Web chat', 'Email'],
    greeting:
      "Consultant at your service. I explain complex offers, compare options, and guide buyers to the right fit.",
    replies: [
      'I pull from your knowledge base and policies — no hallucinated pricing, ever.',
      'Try me with a tricky product question your team gets every week.',
    ],
    callPitch: 'Hear me walk a prospect through a technical evaluation call.',
  },
  {
    id: 'sales-ace',
    name: 'Sales Ace',
    role: 'Close deals',
    color: '#ef4444',
    photo: '/website/agents/sales-ace.png',
    tagline: 'Built to close',
    summary:
      'Sales Ace is built for the final mile. It handles pricing pushback, confirms decision criteria, and drives toward signature — while knowing exactly when to bring in a human closer.',
    highlights: [
      'Handles pricing, discount, and contract questions with guardrails',
      'Detects buying signals and urgency in live conversations',
      'Proposes next steps: trials, contracts, payment links, or calls',
      'Escalates enterprise or custom deals to your account executives',
    ],
    channels: ['Voice', 'Web chat', 'WhatsApp'],
    greeting:
      "Sales Ace reporting in. I handle pricing questions, negotiate next steps, and push for the signature.",
    replies: [
      'I detect buying signals, offer the right incentive, and schedule closers when humans should take over.',
      'Want to see objection handling? Throw me your toughest “not now” line.',
    ],
    callPitch: 'Sample a confident close on a high-intent inbound lead.',
  },
  {
    id: 'executive-brief',
    name: 'Executive Brief',
    role: 'Summaries & KPIs',
    color: '#a855f7',
    photo: '/website/agents/executive-brief.png',
    tagline: 'Briefings in seconds',
    summary:
      'Executive Brief turns raw conversation data into leadership-ready insight. It summarizes calls, chats, and CRM activity so managers and executives see the full picture in minutes.',
    highlights: [
      'Produces daily digests of calls, chats, and pipeline movement',
      'Flags risks: churn signals, SLA breaches, and stuck deals',
      'Highlights wins, upsell opportunities, and team performance trends',
      'Exports summaries to email, Slack, or your BI dashboards',
    ],
    channels: ['Email', 'Web chat', 'API'],
    greeting:
      "Executive Brief here — I distill call transcripts, chat threads, and CRM updates into leadership-ready summaries.",
    replies: [
      'Daily digests, pipeline snapshots, and risk flags — delivered before your standup.',
      'Ask for a sample briefing format or how I integrate with your BI stack.',
    ],
    callPitch: 'Hear a concise executive recap after a complex customer call.',
  },
  {
    id: 'customer-support',
    name: 'Customer Support',
    role: 'Resolve tickets',
    color: '#14b8a6',
    photo: '/website/agents/customer-support.png',
    tagline: 'Support that feels human',
    summary:
      'Customer Support resolves issues on the first contact with empathy and accuracy. It looks up orders, applies policies, and solves problems — escalating only when a human specialist is required.',
    highlights: [
      'Handles refunds, shipping updates, account access, and FAQs',
      'Pulls order history and policy rules before every response',
      'De-escalates frustrated customers with calm, consistent tone',
      'Creates tickets and escalates edge cases with full context',
    ],
    channels: ['Voice', 'Web chat', 'WhatsApp', 'Email'],
    greeting:
      "Hi! I'm Advancall Support. I answer questions about our AI voice & chat packages, billing, integrations, and security — using the same agent that powers our website demo.",
    replies: [
      'I access your policies and order history to solve problems on the first contact.',
      'Try me with a refund, shipping delay, or account access scenario.',
    ],
    callPitch: 'Experience a calm, empathetic support call from start to resolution.',
  },
  {
    id: 'ecommerce-order-taker',
    name: 'Ecommerce Order Taker',
    role: 'Commerce & upsell',
    color: '#3b82f6',
    photo: '/website/agents/ecommerce-order-taker.png',
    tagline: 'Voice & chat commerce',
    summary:
      'Ecommerce Order Taker turns browsers into buyers. It helps shoppers discover products, build carts, apply offers, and complete checkout — over voice, chat, or WhatsApp.',
    highlights: [
      'Recommends products from your catalog with photo and voice search',
      'Builds carts, applies coupons, and sends secure payment links',
      'Upsells complementary items based on basket and browsing context',
      'Syncs orders and customer data back to your store platform',
    ],
    channels: ['Voice', 'WhatsApp', 'Web chat'],
    greeting:
      "Hi! I'm Advancall's Ecommerce agent. Ask what we sell — I'll show Starter, Growth, Enterprise, and add-ons from our live package catalog.",
    replies: [
      'Photo search, catalog recommendations, and payment links — all in one conversation.',
      'Tell me your store type and I’ll demo a product discovery flow.',
    ],
    callPitch: 'Listen to a voice shopping session with smart upsells.',
  },
];
