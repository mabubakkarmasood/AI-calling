const DEFAULT =
  'https://images.unsplash.com/photo-1551434678-e076c223a692?w=960&h=720&fit=crop&q=80';

export type LiveApiHeroVisualMeta = {
  photo: string;
  primaryFloat: { label: string; strong: string };
  secondaryFloat: { label: string; strong: string };
  showAvatars?: boolean;
  photoObjectPosition?: string;
  /** Full marketing illustration — no photo crop or floating chips */
  illustration?: boolean;
  eager?: boolean;
};

export const liveApiHeroVisuals: Record<string, LiveApiHeroVisualMeta> = {
  'live-api-intro': {
    photo: '/website/live-api/storehub-integration-dashboard.png',
    primaryFloat: { label: 'Catalog Live API', strong: 'Products · prices · offers' },
    secondaryFloat: { label: 'Sync', strong: 'Admin panel → agents' },
    illustration: true,
    eager: true,
  },
  'whatsapp-webhook': {
    photo: '/website/live-api/whatsapp-webhook.png',
    primaryFloat: { label: 'Webhook', strong: 'GET verify · POST events' },
    secondaryFloat: { label: 'Inbound', strong: 'Text · images · audio' },
    illustration: true,
  },
  'whatsapp-image-search': {
    photo: '/website/live-api/whatsapp-image-search.png',
    primaryFloat: { label: 'Vision match', strong: 'Photo → SKU' },
    secondaryFloat: { label: 'Reply', strong: 'Cards + discount_price' },
    illustration: true,
  },
  'whatsapp-audio-search': {
    photo: '/website/live-api/whatsapp-audio-search.png',
    primaryFloat: { label: 'Voice note', strong: 'Transcribe → catalog' },
    secondaryFloat: { label: 'Offers', strong: 'Same live promos' },
    illustration: true,
  },
};

export function getLiveApiHeroVisual(id: string): LiveApiHeroVisualMeta {
  return liveApiHeroVisuals[id] ?? {
    photo: DEFAULT,
    primaryFloat: { label: 'Live API', strong: 'Advancall' },
    secondaryFloat: { label: 'Sync', strong: 'Real-time' },
  };
}
