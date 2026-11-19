import type { LucideIcon } from 'lucide-react';
import {
  BarChart3,
  Bot,
  CalendarDays,
  Database,
  HeartPulse,
  Mail,
  MessageCircle,
  MessagesSquare,
  PackageOpen,
  PhoneCall,
  Rocket,
  Settings2,
  Sparkles,
  Users,
  WalletCards,
} from 'lucide-react';

export type V2Feature = {
  title: string;
  desc: string;
  icon: LucideIcon;
  color: string;
};

export const v2Features: V2Feature[] = [
  { title: 'AI Voice Calling', desc: 'Natural, human-like AI calls', icon: PhoneCall, color: '#6558ff' },
  { title: 'Campaigns', desc: 'Multi-channel outreach', icon: Rocket, color: '#39a5f8' },
  { title: 'Automated Follow-ups', desc: 'Never miss a lead', icon: CalendarDays, color: '#5279ff' },
  { title: 'Feeling Detection', desc: 'Understand customer sentiment', icon: HeartPulse, color: '#ff7b68' },
  { title: 'Analytics Dashboards', desc: 'Track performance', icon: BarChart3, color: '#2b9fca' },
  { title: 'WhatsApp Chat', desc: 'Text, audio, image & documents', icon: MessageCircle, color: '#27b86c' },
  { title: 'Fast Chatbot Setup', desc: 'Launch on a website in ~2 minutes', icon: Bot, color: '#28b894' },
  { title: 'Chat Projects', desc: 'Independent projects', icon: MessagesSquare, color: '#4c79ff' },
  { title: 'Tenant-Based Projects', desc: 'Multi-tenant support', icon: Users, color: '#8d66ff' },
  { title: 'Per-Project Catalogs', desc: 'Unique product catalogs', icon: PackageOpen, color: '#f08a3b' },
  { title: 'Knowledge Base', desc: 'Project-specific KB and content', icon: Database, color: '#8458ff' },
  { title: 'Email Automation', desc: 'Bulk email campaigns', icon: Mail, color: '#6c68ff' },
  { title: 'Custom SMTP', desc: 'Use your own mail server', icon: Settings2, color: '#4083ef' },
  { title: 'Usage Tracking', desc: 'Monitor usage by module', icon: BarChart3, color: '#9c62ef' },
  { title: 'Remaining Quotas', desc: 'See limits in real time', icon: WalletCards, color: '#f06a5d' },
  { title: 'Billing & Subscriptions', desc: 'Transparent billing records', icon: WalletCards, color: '#3b75d9' },
  { title: 'Conversation Analytics', desc: 'Deep chat and call insights', icon: BarChart3, color: '#2daf81' },
  { title: 'LightGBM Insights', desc: 'Predictive modeling & scoring', icon: Sparkles, color: '#4e85ea' },
];
