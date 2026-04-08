import { NavLink, useLocation } from 'react-router-dom';
import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  LayoutDashboard,
  Users,
  Megaphone,
  Phone,
  PhoneIncoming,
  FileText,
  Plug,
  CreditCard,
  Settings,
  Bot,
  List,
  Sparkles,
  MailCheck,
  ChevronDown,
  MessageCircle,
  ShoppingBag,
  Shield,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { usePlanFeatures } from '../../hooks/usePlanFeatures';
import { useAuthStore } from '../../store/authStore';

interface NavItem {
  name: string;
  href: string;
  icon: React.ElementType;
  children?: NavItem[];
  feature?: string | string[];
}

const navigation: NavItem[] = [
  { name: 'Dashboard', href: '/', icon: LayoutDashboard },
  {
    name: 'Calling',
    href: '/leads',
    icon: Phone,
    feature: ['lead_management', 'outbound_calling'],
    children: [
      { name: 'Leads', href: '/leads', icon: Users, feature: ['lead_management', 'outbound_calling'] },
      { name: 'Followups', href: '/leads/followup', icon: MailCheck, feature: 'lead_followup_page' },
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
  { name: 'Integrations', href: '/integrations', icon: Plug, feature: ['google_sheets', 'google_calendar', 'gmail', 'crm_zoho', 'crm_salesforce', 'crm_hubspot', 'crm_brevo', 'crm_apollo'] },
  { name: 'Documents', href: '/documents', icon: FileText, feature: ['knowledge_base_calling', 'knowledge_base_chat'] },
  { name: 'Settings', href: '/settings', icon: Settings },
];

function NavItemComponent({ item, index }: { item: NavItem; index: number }) {
  const location = useLocation();
  const isParentActive = location.pathname === item.href;
  const isChildActive = item.children?.some((c) => location.pathname === c.href) ?? false;
  const [expanded, setExpanded] = useState(isParentActive || isChildActive);

  useEffect(() => {
    if (isParentActive || isChildActive) setExpanded(true);
  }, [isParentActive, isChildActive]);

  if (!item.children) {
    return (
      <motion.div
        initial={{ opacity: 0, x: -12 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ delay: index * 0.04, duration: 0.3 }}
      >
        <NavLink
          to={item.href}
          end={item.href === '/'}
          className={({ isActive }) =>
            cn(
              'group flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-200 relative',
              isActive
                ? 'bg-gradient-to-r from-primary-500/10 to-primary-600/5 text-primary-700 dark:text-primary-300 dark:from-primary-500/20 dark:to-primary-600/10 shadow-sm'
                : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100/80 dark:hover:bg-white/5 hover:text-gray-900 dark:hover:text-gray-100'
            )
          }
        >
          {({ isActive }) => (
            <>
              {isActive && (
                <motion.div
                  layoutId="nav-indicator"
                  className="absolute left-0 top-1/2 -translate-y-1/2 w-[3px] h-5 rounded-full bg-gradient-to-b from-primary-500 to-primary-600"
                  transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                />
              )}
              <item.icon className={cn(
                'w-5 h-5 flex-shrink-0 transition-transform duration-200 group-hover:scale-110',
                isActive && 'text-primary-600 dark:text-primary-400'
              )} />
              <span>{item.name}</span>
            </>
          )}
        </NavLink>
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, x: -12 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay: index * 0.04, duration: 0.3 }}
    >
      <div className="flex items-center">
        <NavLink
          to={item.href}
          end
          className={({ isActive }) =>
            cn(
              'group flex-1 flex items-center gap-3 px-3 py-2.5 rounded-l-xl text-sm font-medium transition-all duration-200 relative',
              isActive
                ? 'bg-gradient-to-r from-primary-500/10 to-primary-600/5 text-primary-700 dark:text-primary-300 dark:from-primary-500/20 dark:to-primary-600/10 shadow-sm'
                : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100/80 dark:hover:bg-white/5 hover:text-gray-900 dark:hover:text-gray-100'
            )
          }
        >
          {({ isActive }) => (
            <>
              {isActive && (
                <motion.div
                  layoutId="nav-indicator"
                  className="absolute left-0 top-1/2 -translate-y-1/2 w-[3px] h-5 rounded-full bg-gradient-to-b from-primary-500 to-primary-600"
                  transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                />
              )}
              <item.icon className={cn(
                'w-5 h-5 flex-shrink-0 transition-transform duration-200 group-hover:scale-110',
                isActive && 'text-primary-600 dark:text-primary-400'
              )} />
              <span>{item.name}</span>
            </>
          )}
        </NavLink>
        <button
          onClick={() => setExpanded(!expanded)}
          className={cn(
            'px-2 py-2.5 rounded-r-xl text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 hover:bg-gray-100/80 dark:hover:bg-white/5 transition-all duration-200',
            (isParentActive || isChildActive) && 'bg-gradient-to-r from-transparent to-primary-500/5'
          )}
        >
          <motion.div
            animate={{ rotate: expanded ? 180 : 0 }}
            transition={{ duration: 0.2 }}
          >
            <ChevronDown className="w-4 h-4" />
          </motion.div>
        </button>
      </div>
      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="ml-6 mt-1 space-y-0.5 border-l-2 border-primary-200/60 dark:border-primary-800/40 pl-2">
              {item.children.map((child) => (
                <NavLink
                  key={child.name}
                  to={child.href}
                  className={({ isActive }) =>
                    cn(
                      'group flex items-center gap-2.5 px-3 py-2 rounded-xl text-sm font-medium transition-all duration-200',
                      isActive
                        ? 'bg-primary-50/80 dark:bg-primary-900/20 text-primary-700 dark:text-primary-300'
                        : 'text-gray-500 dark:text-gray-400 hover:bg-gray-100/80 dark:hover:bg-white/5 hover:text-gray-900 dark:hover:text-gray-100'
                    )
                  }
                >
                  <child.icon className="w-4 h-4 flex-shrink-0 transition-transform duration-200 group-hover:scale-110" />
                  {child.name}
                </NavLink>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

export default function Sidebar() {
  const { loading, hasFeature } = usePlanFeatures();
  const fullPlatformAccess = useAuthStore((s) => !!s.user?.full_platform_access);
  const visibleNavigation = navigation
    .map((item) => ({
      ...item,
      children: item.children?.filter((child) => hasFeature(child.feature)),
    }))
    .filter((item) => hasFeature(item.feature) && (!item.children || item.children.length > 0));

  return (
    <aside className="hidden lg:flex lg:w-64 lg:flex-col bg-white/80 dark:bg-gray-900/80 backdrop-blur-xl border-r border-gray-200/60 dark:border-gray-700/60">
      {/* Logo */}
      <div className="flex h-16 items-center gap-3 px-6 border-b border-gray-200/60 dark:border-gray-700/60">
        <div className="relative">
          <div className="flex items-center justify-center w-10 h-10 bg-gradient-to-br from-primary-500 to-primary-700 rounded-xl shadow-lg shadow-primary-500/25">
            <Bot className="w-5 h-5 text-white" />
          </div>
          <div className="absolute -top-0.5 -right-0.5 w-3 h-3 bg-emerald-400 rounded-full border-2 border-white dark:border-gray-900 animate-pulse-soft" />
        </div>
        <div>
          <h1 className="text-base font-bold bg-gradient-to-r from-gray-900 to-gray-600 dark:from-white dark:to-gray-300 bg-clip-text text-transparent">
            AI Caller
          </h1>
          <p className="text-[10px] text-gray-400 dark:text-gray-500 uppercase tracking-[0.2em] font-semibold">Enterprise</p>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {!loading && visibleNavigation.map((item, i) => (
          <NavItemComponent key={item.name} item={item} index={i} />
        ))}
        {!loading && fullPlatformAccess && (
          <div className="pt-3 mt-2 border-t border-gray-200/60 dark:border-gray-700/60">
            <NavLink
              to="/admin"
              className={({ isActive }) =>
                cn(
                  'group flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-200',
                  isActive
                    ? 'bg-amber-500/15 text-amber-800 dark:text-amber-200 ring-1 ring-amber-500/30'
                    : 'text-amber-700 dark:text-amber-400 hover:bg-amber-500/10'
                )
              }
            >
              <Shield className="w-5 h-5 flex-shrink-0" />
              <span>Platform admin</span>
            </NavLink>
            <p className="text-[10px] text-gray-400 dark:text-gray-500 px-3 mt-1 leading-relaxed">
              Opens the operator console (clients, packages, logs). Use the same email if you have admin access.
            </p>
          </div>
        )}
      </nav>

      {/* Footer */}
      <div className="px-4 py-3 border-t border-gray-200/60 dark:border-gray-700/60">
        <div className="flex items-center justify-center gap-2">
          <div className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse-soft" />
          <p className="text-[11px] text-gray-400 dark:text-gray-500 font-medium">v1.0.0 — Online</p>
        </div>
      </div>
    </aside>
  );
}
