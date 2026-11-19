import { useState } from 'react';
import { NavLink, useNavigate, useLocation } from 'react-router-dom';
import {
  LayoutDashboard, Building2, DollarSign, Tag,
  Phone, Megaphone, Plug, Database, Bot, Settings, Shield,
  Mail, LogOut, Link2, ChevronDown, ChevronRight, MessageCircle,
  AlertTriangle, Activity, Layers, ShoppingCart, Package, Ticket,
  CreditCard, UserX, ClipboardList, SlidersHorizontal, Mic2,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { useAdminStore } from '../../store/adminStore';

interface NavItem {
  name: string;
  href: string;
  icon: typeof LayoutDashboard;
  permission?: string;
  superAdminOnly?: boolean;
  children?: NavItem[];
}

interface NavGroup {
  label: string;
  items: NavItem[];
  defaultOpen?: boolean;
}

const navStructure: (NavItem | NavGroup)[] = [
  { name: 'Dashboard', href: '/admin/dashboard', icon: LayoutDashboard },
  {
    label: 'Sales',
    defaultOpen: true,
    items: [
      { name: 'Clients', href: '/admin/tenants', icon: Building2, permission: 'tenants' },
      { name: 'Orders', href: '/admin/orders', icon: ShoppingCart, permission: 'billing' },
      { name: 'Payments', href: '/admin/payments/logs', icon: CreditCard, permission: 'billing' },
      { name: 'Cancellations', href: '/admin/cancellations', icon: UserX, permission: 'billing' },
      { name: 'Usage log', href: '/admin/usage-log', icon: ClipboardList, permission: 'billing' },
      { name: 'Revenue', href: '/admin/revenue', icon: DollarSign, permission: 'billing' },
    ],
  },
  {
    label: 'Catalog',
    defaultOpen: true,
    items: [
      { name: 'Packages', href: '/admin/plans', icon: Package, permission: 'plans' },
      { name: 'Promotions', href: '/admin/promos', icon: Tag, permission: 'promos' },
      { name: 'Coupon codes', href: '/admin/coupon-codes', icon: Ticket, permission: 'promos' },
    ],
  },
  { name: 'Modules', href: '/admin/modules', icon: Layers, permission: 'tenants' },
  { name: 'Providers', href: '/admin/providers', icon: Plug, permission: 'tenants' },

  {
    name: 'Config',
    href: '/admin/config/twilio',
    icon: SlidersHorizontal,
    permission: 'system',
    children: [
      { name: 'Twilio & SendGrid', href: '/admin/config/twilio', icon: Phone, permission: 'system' },
      { name: 'OpenAI', href: '/admin/config/openai', icon: Bot, permission: 'system' },
      { name: 'ElevenLabs', href: '/admin/config/elevenlabs', icon: Mic2, permission: 'system' },
    ],
  },

  {
    label: 'Website',
    defaultOpen: true,
    items: [
      { name: 'Contact Us', href: '/admin/website/contact', icon: Mail, permission: 'system' },
    ],
  },

  {
    label: 'Panel',
    defaultOpen: true,
    items: [
      { name: 'Chat Panel', href: '/admin/panel/chat', icon: MessageCircle, permission: 'tenants' },
    ],
  },

  {
    label: 'Monitoring',
    defaultOpen: true,
    items: [
      { name: 'Calls', href: '/admin/calls', icon: Phone, permission: 'calls' },
      { name: 'Campaigns', href: '/admin/campaigns', icon: Megaphone, permission: 'calls' },
      { name: 'Integrations', href: '/admin/integrations', icon: Plug, permission: 'integrations' },
      { name: 'Knowledge Base', href: '/admin/knowledge-base', icon: Database, permission: 'system' },
      { name: 'Chatbots', href: '/admin/chatbots', icon: MessageCircle, permission: 'users' },
    ],
  },

  { name: 'AI Control', href: '/admin/ai-control', icon: Bot, permission: 'system' },

  {
    label: 'Log',
    defaultOpen: true,
    items: [
      { name: 'Platform activity', href: '/admin/logs', icon: Activity, permission: 'system' },
      { name: 'Errors', href: '/admin/errors', icon: AlertTriangle, permission: 'system' },
    ],
  },

  {
    label: 'System',
    items: [
      { name: 'API Costs', href: '/admin/api-costs', icon: DollarSign, permission: 'system' },
      { name: 'Settings', href: '/admin/settings', icon: Settings, permission: 'system' },
      { name: 'Emails', href: '/admin/emails', icon: Mail, permission: 'system' },
    ],
  },

  { name: 'Admins', href: '/admin/admins', icon: Shield, superAdminOnly: true },
];

function hasPermission(admin: any, permission?: string, superAdminOnly?: boolean): boolean {
  if (!admin) return false;
  if (admin.role === 'super_admin') return true;
  if (superAdminOnly) return false;
  if (!permission) return true;
  const perms: string[] = admin.permissions || [];
  if (perms.includes(permission)) return true;
  if (permission === 'plans' && perms.includes('billing')) return true;
  if (permission === 'billing' && perms.includes('plans')) return true;
  if (permission === 'tenants' && perms.includes('system')) return true;
  if (permission === 'calls' && perms.includes('monitoring')) return true;
  if (permission === 'integrations' && perms.includes('system')) return true;
  return false;
}

function isNavGroup(item: NavItem | NavGroup): item is NavGroup {
  return 'items' in item && !('href' in item);
}

function SidebarGroup({ group, admin }: { group: NavGroup; admin: any }) {
  const visibleItems = group.items.filter(i => hasPermission(admin, i.permission, i.superAdminOnly));
  const [open, setOpen] = useState(group.defaultOpen ?? false);

  if (visibleItems.length === 0) return null;

  return (
    <div>
      <button onClick={() => setOpen(!open)}
        className="flex items-center justify-between w-full px-3 py-2 text-xs font-semibold text-gray-400 uppercase tracking-wider hover:text-gray-600 dark:hover:text-gray-300">
        {group.label}
        {open ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
      </button>
      {open && (
        <div className="ml-2 space-y-0.5">
          {visibleItems.map((item) => <SidebarLink key={item.href} item={item} admin={admin} />)}
        </div>
      )}
    </div>
  );
}

function SidebarLink({ item, admin }: { item: NavItem; admin?: any }) {
  const location = useLocation();
  const hasChildren = item.children && item.children.length > 0;
  const visibleChildren = hasChildren
    ? item.children!.filter(c => hasPermission(admin, c.permission, c.superAdminOnly))
    : [];

  // Auto-expand when a child route is active
  const childActive = visibleChildren.some(c => location.pathname.startsWith(c.href));
  const [open, setOpen] = useState(childActive);

  if (hasChildren && visibleChildren.length > 0) {
    return (
      <div>
        <div className="flex items-center gap-1">
          <NavLink
            to={item.href}
            className={({ isActive }) =>
              cn(
                'flex-1 flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition-all',
                isActive || childActive
                  ? 'bg-gradient-to-r from-amber-500/10 to-orange-600/5 text-amber-700 dark:text-amber-300'
                  : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100/80 dark:hover:bg-white/5 hover:text-gray-900 dark:hover:text-gray-100'
              )
            }
          >
            <item.icon className="w-4 h-4 flex-shrink-0" />
            {item.name}
          </NavLink>
          <button
            onClick={() => setOpen(o => !o)}
            className="p-1.5 rounded-lg text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 hover:bg-gray-100 dark:hover:bg-white/5 transition-colors"
          >
            {open ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
          </button>
        </div>
        {open && (
          <div className="ml-4 mt-0.5 pl-3 border-l border-gray-200 dark:border-gray-700 space-y-0.5">
            {visibleChildren.map(child => (
              <NavLink
                key={child.href}
                to={child.href}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-2.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-all',
                    isActive
                      ? 'text-amber-700 dark:text-amber-300 bg-amber-50/60 dark:bg-amber-900/10'
                      : 'text-gray-500 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200 hover:bg-gray-100/60 dark:hover:bg-white/5'
                  )
                }
              >
                <child.icon className="w-3.5 h-3.5 flex-shrink-0" />
                {child.name}
              </NavLink>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <NavLink
      to={item.href}
      className={({ isActive }) =>
        cn(
          'group flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition-all',
          isActive
            ? 'bg-gradient-to-r from-amber-500/10 to-orange-600/5 text-amber-700 dark:text-amber-300'
            : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100/80 dark:hover:bg-white/5 hover:text-gray-900 dark:hover:text-gray-100'
        )
      }
    >
      <item.icon className="w-4 h-4 flex-shrink-0" />
      {item.name}
    </NavLink>
  );
}

export default function AdminSidebar() {
  const { admin, logout } = useAdminStore();
  const navigate = useNavigate();
  const handleLogout = () => {
    logout();
    navigate('/admin', { replace: true });
  };

  return (
    <aside className="hidden lg:flex lg:w-60 lg:flex-col bg-white/80 dark:bg-gray-900/80 backdrop-blur-xl border-r border-gray-200/60 dark:border-gray-700/60">
      <div className="flex h-14 items-center gap-3 px-4 border-b border-gray-200/60 dark:border-gray-700/60">
        <div className="flex items-center justify-center w-8 h-8 bg-gradient-to-br from-amber-500 to-orange-600 rounded-lg shadow-lg">
          <Shield className="w-4 h-4 text-white" />
        </div>
        <div>
          <h1 className="text-sm font-bold bg-gradient-to-r from-gray-900 to-gray-600 dark:from-white dark:to-gray-300 bg-clip-text text-transparent">Admin Panel</h1>
          <p className="text-[9px] text-gray-400 uppercase tracking-wider">{admin?.role?.replace('_', ' ') || 'Admin'}</p>
        </div>
      </div>

      <nav className="flex-1 px-2 py-3 space-y-0.5 overflow-y-auto text-sm">
        {navStructure.map((item, idx) => {
          if (isNavGroup(item)) {
            return <SidebarGroup key={item.label} group={item} admin={admin} />;
          }
          if (!hasPermission(admin, item.permission, item.superAdminOnly)) return null;
          return <SidebarLink key={item.href} item={item} admin={admin} />;
        })}
      </nav>

      <div className="px-3 py-2 border-t border-gray-200/60 dark:border-gray-700/60 space-y-1">
        <a href="/" className="flex items-center gap-2 w-full px-3 py-1.5 text-xs text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-white/5 rounded-lg transition-colors">
          <Link2 className="w-3 h-3" /> View main app
        </a>
        <p className="text-[10px] text-gray-400 truncate px-3">{admin?.email}</p>
        <button onClick={handleLogout} className="flex items-center gap-2 w-full px-3 py-1.5 text-xs text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-white/5 rounded-lg transition-colors">
          <LogOut className="w-3 h-3" /> Logout
        </button>
      </div>
    </aside>
  );
}
