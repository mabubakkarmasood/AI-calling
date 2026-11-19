const DEFAULT =
  'https://images.unsplash.com/photo-1551434678-e076c223a692?w=960&h=720&fit=crop&q=80';

/** Hero photos per feature slug — verified Unsplash URLs (w=960&h=720). */
export const featureHeroImages: Record<string, string> = {
  'ai-voice-calling': '/website/features/ai-voice-calling-hero.png',
  campaigns: '/website/features/campaigns-hero.png',
  'automated-follow-ups':
    'https://images.unsplash.com/photo-1611224923853-80b023f02d71?w=960&h=720&fit=crop&q=80',
  'feeling-detection': '/website/features/feeling-detection-hero.png',
  'analytics-dashboards':
    'https://images.unsplash.com/photo-1551288049-bebda4e38f71?w=960&h=720&fit=crop&q=80',
  'whatsapp-chat':
    'https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=960&h=720&fit=crop&q=80',
  'fast-chatbot-setup':
    'https://images.unsplash.com/photo-1551650975-87deedd944c3?w=960&h=720&fit=crop&q=80',
  'chat-projects':
    'https://images.unsplash.com/photo-1522071820081-009f0129c71c?w=960&h=720&fit=crop&q=80',
  'tenant-based-projects':
    'https://images.unsplash.com/photo-1497366216548-37526070297c?w=960&h=720&fit=crop&q=80',
  'per-project-catalogs':
    'https://images.unsplash.com/photo-1441986300917-64674bd600d8?w=960&h=720&fit=crop&q=80',
  'knowledge-base':
    'https://images.unsplash.com/photo-1481627834876-b7833e8f5570?w=960&h=720&fit=crop&q=80',
  'email-automation':
    'https://images.unsplash.com/photo-1563986768609-322da13575f3?w=960&h=720&fit=crop&q=80',
  'custom-smtp':
    'https://images.unsplash.com/photo-1558494949-ef010cbdcc31?w=960&h=720&fit=crop&q=80',
  'usage-tracking':
    'https://images.unsplash.com/photo-1504868584819-f8e8b4b6d7e3?w=960&h=720&fit=crop&q=80',
  'remaining-quotas':
    'https://images.unsplash.com/photo-1454165804606-c3d57bc86b40?w=960&h=720&fit=crop&q=80',
  'billing-subscriptions':
    'https://images.unsplash.com/photo-1554224155-6726b3ff858f?w=960&h=720&fit=crop&q=80',
  'conversation-analytics':
    'https://images.unsplash.com/photo-1573164713988-8665fc963095?w=960&h=720&fit=crop&q=80',
  'lightgbm-insights':
    'https://images.unsplash.com/photo-1555949963-aa79dcee981c?w=960&h=720&fit=crop&q=80',
};

/** Full-width marketing art — hide photo overlays in FeatureHeroVisual */
export const featureHeroIllustrations: ReadonlySet<string> = new Set([
  'ai-voice-calling',
  'campaigns',
  'feeling-detection',
]);

export function getFeatureHeroImage(slug: string): string {
  return featureHeroImages[slug] ?? DEFAULT;
}

export function isFeatureHeroIllustration(slug: string): boolean {
  return featureHeroIllustrations.has(slug);
}

export { DEFAULT as featureHeroFallbackImage };
