import type { ElementType } from 'react';
import {
  Briefcase,
  Headphones,
  Megaphone,
  PhoneCall,
  ShoppingCart,
  Sparkles,
  UserCircle,
  Users,
} from 'lucide-react';

const PRESET_ICONS: Record<string, ElementType> = {
  marketing_pro: Megaphone,
  cold_caller: PhoneCall,
  warm_outreach: Users,
  consultant: Briefcase,
  sales_ace: Sparkles,
  executive_brief: UserCircle,
  customer_support: Headphones,
  ecommerce_order_taker: ShoppingCart,
};

export function AgentPresetIcon({
  presetId,
  className = 'w-8 h-8 text-primary-600 dark:text-primary-400',
}: {
  presetId: string;
  className?: string;
}) {
  const Icon = PRESET_ICONS[presetId] || UserCircle;
  return <Icon className={className} aria-hidden />;
}
