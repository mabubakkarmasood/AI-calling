import type { ElementType } from 'react';
import {
  LayoutDashboard,
  Users,
  Megaphone,
  Phone,
  PhoneIncoming,
  FileText,
  Plug,
  CreditCard,
  Gauge,
  Settings,
  List,
  Sparkles,
  MailCheck,
  MessageCircle,
  ShoppingBag,
} from 'lucide-react';

export interface MainNavItem {
  name: string;
  href: string;
  icon: ElementType;
  children?: MainNavItem[];
  feature?: string | string[];
}

/** Same items as desktop sidebar — used for mobile drawer + lg sidebar */
export const MAIN_NAV: MainNavItem[] = [
  { name: 'Dashboard', href: '/', icon: LayoutDashboard },
  {
    name: 'Calling',
    href: '/leads',
    icon: Phone,
    feature: ['lead_management', 'outbound_calling', 'lead_followup_page', 'bulk_email', 'campaigns', 'lists', 'inbound_calling'],
    children: [
      { name: 'Leads', href: '/leads', icon: Users, feature: ['lead_management', 'outbound_calling'] },
      { name: 'Followups', href: '/leads/followup', icon: MailCheck, feature: 'lead_followup_page' },
      { name: 'Bulk Email', href: '/bulk-email', icon: MailCheck, feature: 'bulk_email' },
      { name: 'Call History', href: '/calls', icon: Phone, feature: 'outbound_calling' },
      { name: 'Campaign', href: '/campaigns', icon: Megaphone, feature: 'campaigns' },
      { name: 'List', href: '/lists', icon: List, feature: 'lists' },
      { name: 'Inbound Settings', href: '/inbound', icon: PhoneIncoming, feature: 'inbound_calling' },
    ],
  },
  { name: 'AI Notetaker', href: '/ai-notes', icon: Sparkles, feature: 'ai_notes' },
  {
    name: 'Chat & WhatsApp',
    href: '/customer-support',
    icon: MessageCircle,
    feature: ['customer_support_mode', 'whatsapp', 'products_catalog'],
    children: [
      { name: 'Customer Support', href: '/customer-support', icon: MessageCircle, feature: 'customer_support_mode' },
      { name: 'Products', href: '/products', icon: ShoppingBag, feature: 'products_catalog' },
      { name: 'WhatsApp', href: '/whatsapp', icon: Phone, feature: 'whatsapp' },
    ],
  },
  { name: 'Billing', href: '/billing', icon: CreditCard },
  { name: 'Usage', href: '/usage', icon: Gauge },
  {
    name: 'Integrations',
    href: '/integrations',
    icon: Plug,
    feature: ['google_sheets', 'google_calendar', 'gmail', 'crm_zoho', 'crm_salesforce', 'crm_hubspot', 'crm_brevo', 'crm_apollo'],
  },
  { name: 'Documents', href: '/documents', icon: FileText, feature: ['knowledge_base_calling', 'knowledge_base_chat'] },
  { name: 'Settings', href: '/settings', icon: Settings },
];

export function filterVisibleMainNav(
  items: MainNavItem[],
  hasFeature: (f?: string | string[]) => boolean,
): MainNavItem[] {
  return items
    .map((item) => ({
      ...item,
      children: item.children?.filter((child) => hasFeature(child.feature)),
    }))
    .filter((item) => hasFeature(item.feature) && (!item.children || item.children.length > 0));
}
