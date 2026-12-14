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
  CalendarCheck,
  Gauge,
  Settings,
  List,
  Sparkles,
  MailCheck,
  MessageCircle,
  BarChart3,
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
  { name: 'Dashboard', href: '/app', icon: LayoutDashboard },
  {
    name: 'Calling',
    href: '/app/leads',
    icon: Phone,
    feature: ['lead_management', 'outbound_calling', 'lead_followup_page', 'campaigns', 'lists', 'inbound_calling'],
    children: [
      { name: 'Leads', href: '/app/leads', icon: Users, feature: ['lead_management', 'outbound_calling'] },
      { name: 'Followups', href: '/app/leads/followup', icon: MailCheck, feature: 'lead_followup_page' },
      { name: 'Call History', href: '/app/calls', icon: Phone, feature: ['outbound_calling', 'inbound_calling'] },
      { name: 'Campaign', href: '/app/campaigns', icon: Megaphone, feature: 'campaigns' },
      { name: 'List', href: '/app/lists', icon: List, feature: 'lists' },
      { name: 'Inbound Settings', href: '/app/inbound', icon: PhoneIncoming, feature: ['inbound_calling', 'outbound_calling'] },
      { name: 'Documents', href: '/app/documents', icon: FileText, feature: ['knowledge_base_calling', 'knowledge_base_chat'] },
    ],
  },
  {
    name: 'Email',
    href: '/app/bulk-email',
    icon: MailCheck,
    feature: 'bulk_email',
    children: [
      { name: 'Bulk Email', href: '/app/bulk-email', icon: MailCheck, feature: 'bulk_email' },
    ],
  },
  {
    name: 'Analytics',
    href: '/app/analytics/chat',
    icon: BarChart3,
    feature: ['chat_projects', 'embed_chat_widget'],
    children: [
      { name: 'Chat', href: '/app/analytics/chat', icon: BarChart3, feature: ['chat_projects', 'embed_chat_widget'] },
    ],
  },
  {
    name: 'Chat',
    href: '/app/chat',
    icon: MessageCircle,
    feature: ['chat_projects', 'embed_chat_widget', 'products_catalog', 'knowledge_base_chat', 'product_projects'],
    children: [
      { name: 'Chat Agents', href: '/app/chat', icon: MessageCircle, feature: ['chat_projects', 'embed_chat_widget'] },
      { name: 'Product Catalogs', href: '/app/chat/catalogs', icon: MessageCircle, feature: ['products_catalog', 'product_projects'] },
    ],
  },
  { name: 'Appointments', href: '/app/appointments', icon: CalendarCheck },
  { name: 'Billing', href: '/app/billing', icon: CreditCard },
  { name: 'Usage', href: '/app/usage', icon: Gauge },
  {
    name: 'Integrations',
    href: '/app/integrations',
    icon: Plug,
    feature: ['google_sheets', 'google_calendar', 'gmail', 'crm_zoho', 'crm_salesforce', 'crm_hubspot', 'crm_brevo', 'crm_apollo'],
  },
  { name: 'AI Notetaker', href: '/app/ai-notes', icon: Sparkles, feature: 'ai_notes' },
  { name: 'Settings', href: '/app/settings', icon: Settings },
];

export function filterVisibleMainNav(
  items: MainNavItem[],
  hasFeature: (f?: string | readonly string[]) => boolean,
): MainNavItem[] {
  return items
    .map((item) => ({
      ...item,
      children: item.children?.filter((child) => hasFeature(child.feature)),
    }))
    .filter((item) => hasFeature(item.feature) && (!item.children || item.children.length > 0));
}
