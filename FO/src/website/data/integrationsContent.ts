export type IntegrationAuthType = 'oauth' | 'api_key';

export type WebsiteIntegration = {
  slug: string;
  name: string;
  desc: string;
  color: string;
  logo: string;
  category: 'CRM' | 'Productivity' | 'Marketing';
  summary: string;
  authType: IntegrationAuthType;
  authLabel: string;
  syncs: string[];
  prerequisites: string[];
  steps: { title: string; body: string }[];
};

export const websiteIntegrations: WebsiteIntegration[] = [
  {
    slug: 'hubspot',
    name: 'HubSpot',
    desc: 'Sync contacts & deals',
    color: '#ff7a59',
    logo: '/website/integrations/hubspot.svg',
    category: 'CRM',
    summary:
      'Connect HubSpot to push leads from Advancall, log call engagements, and keep contact records aligned with your pipeline.',
    authType: 'oauth',
    authLabel: 'HubSpot OAuth',
    syncs: [
      'Contacts and lead fields from campaigns and inbound calls',
      'Call outcomes and notes as CRM engagements',
      'Two-way updates when your team works deals in HubSpot',
    ],
    prerequisites: [
      'An Advancall workspace with CRM integrations enabled on your plan',
      'HubSpot account with permission to install connected apps',
      'Pop-ups allowed in your browser for the OAuth window',
    ],
    steps: [
      {
        title: 'Open Integrations in your workspace',
        body: 'Sign in to Advancall, then open Integrations from your workspace sidebar (Integrations in the app menu).',
      },
      {
        title: 'Start HubSpot connection',
        body: 'Find the HubSpot card and click Connect. A secure sign-in window opens — log in with the HubSpot portal you want to sync.',
      },
      {
        title: 'Approve permissions',
        body: 'Review the requested scopes and allow access. Advancall only uses the access needed to sync contacts and log call activity.',
      },
      {
        title: 'Confirm connected status',
        body: 'When you return to Advancall, the HubSpot card should show as connected. New leads and completed calls will sync according to your workspace settings.',
      },
      {
        title: 'Run a test lead or call',
        body: 'Create a test lead or place a short outbound call, then verify the record appears in HubSpot within a few minutes.',
      },
    ],
  },
  {
    slug: 'zoho-crm',
    name: 'Zoho CRM',
    desc: 'Manage your pipeline',
    color: '#e42527',
    logo: '/website/integrations/zoho.svg',
    category: 'CRM',
    summary:
      'Link Zoho CRM so leads, contacts, and call results from Advancall land in the modules your sales team already uses.',
    authType: 'oauth',
    authLabel: 'Zoho OAuth',
    syncs: [
      'Leads and contacts created from AI calls and forms',
      'Call disposition and notes on related records',
      'Pipeline visibility for managers without manual exports',
    ],
    prerequisites: [
      'Advancall account with CRM integration access',
      'Zoho CRM user with rights to authorize third-party apps',
      'Pop-ups enabled for OAuth',
    ],
    steps: [
      {
        title: 'Go to Integrations',
        body: 'After signing in, open Integrations from your Advancall dashboard navigation.',
      },
      {
        title: 'Connect Zoho CRM',
        body: 'Click Connect on the Zoho CRM card. Choose the correct Zoho data center if prompted and sign in.',
      },
      {
        title: 'Grant access',
        body: 'Accept the connection so Advancall can create and update CRM records on your behalf.',
      },
      {
        title: 'Verify the connection',
        body: 'The card will show a connected state. Disconnect anytime from the same screen if you need to switch portals.',
      },
      {
        title: 'Validate with a sample record',
        body: 'Sync a test lead from Advancall and confirm it appears under the expected module in Zoho CRM.',
      },
    ],
  },
  {
    slug: 'salesforce',
    name: 'Salesforce',
    desc: 'Enterprise ready',
    color: '#00a1e0',
    logo: '/website/integrations/salesforce.svg',
    category: 'CRM',
    summary:
      'Enterprise teams use Salesforce with Advancall to log calls as tasks, sync leads, and keep revenue data consistent across channels.',
    authType: 'oauth',
    authLabel: 'Salesforce OAuth',
    syncs: [
      'Leads and contacts mapped to your Salesforce objects',
      'Call activity logged as tasks or activities',
      'Outcomes from campaigns available for reporting in CRM',
    ],
    prerequisites: [
      'Salesforce edition that allows API-connected apps',
      'Advancall plan including Salesforce integration',
      'Profile permission to authorize connected applications',
    ],
    steps: [
      {
        title: 'Open Advancall Integrations',
        body: 'Sign in and navigate to Integrations in your workspace.',
      },
      {
        title: 'Connect Salesforce',
        body: 'Click Connect on Salesforce and sign in to the org you want to link (production or sandbox).',
      },
      {
        title: 'Approve the connected app',
        body: 'Complete Salesforce’s consent screen. Your admin may need to allow the app if your org uses strict API policies.',
      },
      {
        title: 'Check connected status',
        body: 'Return to Advancall — the Salesforce card should show connected. Reconnect if you rotate orgs or sandboxes.',
      },
      {
        title: 'Test lead and call logging',
        body: 'Run a test call or import a lead, then confirm the related lead/contact and activity appear in Salesforce.',
      },
    ],
  },
  {
    slug: 'brevo',
    name: 'Brevo',
    desc: 'Email & marketing',
    color: '#0b996e',
    logo: '/website/integrations/brevo.svg',
    category: 'Marketing',
    summary:
      'Brevo (formerly Sendinblue) keeps marketing lists and contact attributes in sync with voice and chat outcomes from Advancall.',
    authType: 'api_key',
    authLabel: 'Brevo API key',
    syncs: [
      'Contacts and list membership updates',
      'Attributes useful for segmentation after calls or campaigns',
      'Event-style updates when calls complete (per your workspace rules)',
    ],
    prerequisites: [
      'Brevo account with API access',
      'An API key v3 from Brevo → SMTP & API → API keys',
      'Advancall CRM/marketing integration enabled on your subscription',
    ],
    steps: [
      {
        title: 'Create a Brevo API key',
        body: 'In Brevo, open SMTP & API, create an API key, and copy it. Store it securely — you will paste it once into Advancall.',
      },
      {
        title: 'Open Integrations in Advancall',
        body: 'Sign in and go to the Integrations page in your workspace.',
      },
      {
        title: 'Connect with your API key',
        body: 'Click Connect on Brevo, paste your API key in the dialog, and submit. Advancall validates the key before saving.',
      },
      {
        title: 'Confirm connected',
        body: 'When validation succeeds, the Brevo card shows connected. You can disconnect or rotate keys from the same card.',
      },
      {
        title: 'Sync a test contact',
        body: 'Add or update a contact in Advancall and confirm it appears in the expected Brevo list or audience.',
      },
    ],
  },
  {
    slug: 'apollo',
    name: 'Apollo.io',
    desc: 'Find & enrich leads',
    color: '#6366f1',
    logo: '/website/integrations/apollo.svg',
    category: 'Marketing',
    summary:
      'Apollo.io enrichment and outbound data stay aligned with Advancall so reps call the right prospects and log results automatically.',
    authType: 'api_key',
    authLabel: 'Apollo API key',
    syncs: [
      'Contact sync and enrichment fields where configured',
      'Call outcomes attached to Apollo records',
      'Better list hygiene between prospecting and AI dialers',
    ],
    prerequisites: [
      'Apollo.io plan with API access',
      'API key from Apollo settings',
      'Advancall integration feature on your package',
    ],
    steps: [
      {
        title: 'Get your Apollo API key',
        body: 'In Apollo.io, open Settings → Integrations → API and create or copy an API key.',
      },
      {
        title: 'Go to Advancall Integrations',
        body: 'Sign in to your workspace and open Integrations from the sidebar.',
      },
      {
        title: 'Paste the API key',
        body: 'Click Connect on Apollo.io, enter the key in the secure dialog, and save. Advancall verifies the key before connecting.',
      },
      {
        title: 'Verify connection',
        body: 'The Apollo card should display a connected badge. Update the key anytime from the same screen if you rotate credentials.',
      },
      {
        title: 'Test enrichment or logging',
        body: 'Run a small campaign or test call and confirm the contact and outcome appear in Apollo as expected.',
      },
    ],
  },
  {
    slug: 'google-workspace',
    name: 'Google Workspace',
    desc: 'Docs, Calendar, Gmail',
    color: '#4285f4',
    logo: '/website/integrations/google-workspace.svg',
    category: 'Productivity',
    summary:
      'Google Workspace connects Gmail, Calendar, and Google Sheets so leads, call logs, and orders can flow into spreadsheets your team already uses.',
    authType: 'oauth',
    authLabel: 'Google OAuth',
    syncs: [
      'Google Sheets export for leads, call outcomes, and orders (sheet IDs you configure)',
      'Calendar and Gmail features where enabled on your plan',
      'Optional use of your own Google Cloud OAuth app if your IT team requires it',
    ],
    prerequisites: [
      'Google Workspace or Gmail account used for business data',
      'Spreadsheet IDs ready if you plan to sync leads or call logs to Sheets',
      'Pop-ups allowed for Google sign-in',
    ],
    steps: [
      {
        title: 'Open Integrations',
        body: 'Sign in to Advancall and go to Integrations in your workspace.',
      },
      {
        title: 'Connect Google',
        body: 'Click Connect on Google Workspace and complete Google sign-in in the popup. Pick the account that owns your target spreadsheets.',
      },
      {
        title: 'Configure Google Sheets (optional)',
        body: 'After connecting, enter Spreadsheet IDs and tab names for Leads, Call Outcomes, and Orders if you want automatic row sync. Save the configuration on the same page.',
      },
      {
        title: 'Share spreadsheets correctly',
        body: 'Ensure the connected Google account can edit the spreadsheets you referenced. Create dedicated tabs if you want clean imports.',
      },
      {
        title: 'Test a row sync',
        body: 'Trigger a test lead or completed call and confirm a new row appears in the configured sheet within a short time.',
      },
    ],
  },
];

export function getIntegrationBySlug(slug: string | undefined): WebsiteIntegration | undefined {
  if (!slug) return undefined;
  return websiteIntegrations.find((item) => item.slug === slug);
}

/** Home page grid — same six cards, without full guide fields duplicated in JSX */
export const nativeIntegrations = websiteIntegrations.map(({ name, desc, color, logo }) => ({
  name,
  desc,
  color,
  logo,
}));

export const integrationsNavHref = {
  main: '/connect/integrations',
  v5: '/connect/integrations',
} as const;

/** Logged-in workspace — connect and manage integrations */
export const appIntegrationsHref = '/app/integrations';
