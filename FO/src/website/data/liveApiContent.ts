export type LiveApiEndpoint = {
  method: 'GET' | 'POST' | 'PUT' | 'DELETE';
  path: string;
  note?: string;
};

export type LiveApiCapabilityBlock = {
  id: string;
  title: string;
  description: string;
  endpoints?: LiveApiEndpoint[];
  bullets?: string[];
};

export const catalogLiveApiBlock: LiveApiCapabilityBlock = {
  id: 'catalog-live-api',
  title: 'Catalog Live API',
  description:
    'Sync products, prices, and discount_price from your admin panel — agents read the same catalog on voice and chat.',
  endpoints: [
    { method: 'POST', path: '/api/catalog/v1/products', note: 'Add product' },
    { method: 'PUT', path: '/api/catalog/v1/products/{store_product_id}', note: 'Update offer' },
    { method: 'DELETE', path: '/api/catalog/v1/products/{store_product_id}', note: 'Remove / soft-delete' },
    { method: 'GET', path: '/api/catalog/v1/sync/status', note: 'Live sync health' },
  ],
};

/** Home page hero sections (Contact-style split layout). */
export const liveApiHomeSections: LiveApiCapabilityBlock[] = [
  {
    id: 'whatsapp-webhook',
    title: 'Live WhatsApp webhook',
    description:
      'Meta delivers inbound messages, delivery receipts, and media events to your Advancall workspace in real time.',
    endpoints: [
      { method: 'GET', path: '/api/whatsapp/webhook', note: 'Meta subscription verify' },
      { method: 'POST', path: '/api/whatsapp/webhook', note: 'Inbound text, images & audio' },
    ],
  },
  {
    id: 'whatsapp-image-search',
    title: 'WhatsApp image search',
    description:
      'Shoppers send a product photo on WhatsApp; vision + catalog search return matching SKUs, prices, and buy links.',
    bullets: [
      'Triggered on inbound image media via webhook',
      'Catalog vision + keyword match on your live products',
      'Replies with product cards and current discount_price',
    ],
  },
  {
    id: 'whatsapp-audio-search',
    title: 'WhatsApp audio search',
    description:
      'Voice notes are transcribed and run against your catalog so agents answer with the right items and promos.',
    bullets: [
      'Inbound audio on /api/whatsapp/webhook',
      'Speech-to-text then catalog query',
      'Same live prices & offers as your admin panel',
    ],
  },
];

/** Full list for docs / deep links (see catalog_api.py, whatsapp.py). */
export const liveApiCapabilities: LiveApiCapabilityBlock[] = [
  liveApiHomeSections[0],
  catalogLiveApiBlock,
  ...liveApiHomeSections.slice(1),
];
