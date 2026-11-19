import { headerPhone } from './homeContent';

export const contactEmail = 'hello@advancall.com';

export const contactSalesEmail = 'sales@advancall.com';

export const contactChannels = [
  {
    title: 'Talk to sales',
    description: 'Demos, pricing, and enterprise deployments.',
    href: `tel:${headerPhone.replace(/\D/g, '')}`,
    label: headerPhone,
  },
  {
    title: 'General inquiries',
    description: 'Partnerships, press, and product questions.',
    href: `mailto:${contactEmail}`,
    label: contactEmail,
  },
  {
    title: 'Customer support',
    description: 'Help with your account, billing, or integrations.',
    href: `mailto:${contactSalesEmail}`,
    label: contactSalesEmail,
  },
];

export const contactOffices = [
  { region: 'Americas', detail: 'Remote-first · US & Canada coverage' },
  { region: 'EMEA', detail: 'Enterprise support across UK & EU time zones' },
  { region: 'APAC', detail: 'Voice & WhatsApp deployments in Asia-Pacific' },
];

/** Google Maps embed (Share → Embed map). Update with your office pin when ready. */
export const contactMapEmbedUrl =
  'https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d387190.2799161981!2d-74.259873687154!3d40.69767004374833!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x89c24fa5df33a053%3A0xbef4ba112782fe!2sNew%20York%2C%20NY%2C%20USA!5e0!3m2!1sen!2sus!4v1710000000000!5m2!1sen!2sus';
