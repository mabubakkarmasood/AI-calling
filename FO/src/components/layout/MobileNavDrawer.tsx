import { NavLink, useLocation } from 'react-router-dom';
import { useEffect, useRef } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X, Shield } from 'lucide-react';
import { cn } from '../../lib/utils';
import { usePlanFeatures } from '../../hooks/usePlanFeatures';
import { useAuthStore } from '../../store/authStore';
import { MAIN_NAV, filterVisibleMainNav, type MainNavItem } from './mainNavConfig';

/** Always reachable while plan features are still loading (sidebar is empty until then). */
const FALLBACK_LINKS: { name: string; href: string }[] = [
  { name: 'Dashboard', href: '/app' },
  { name: 'Appointments', href: '/app/appointments' },
  { name: 'Billing', href: '/app/billing' },
  { name: 'Settings', href: '/app/settings' },
];

export default function MobileNavDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const location = useLocation();
  const { loading, hasFeature } = usePlanFeatures();
  const fullPlatformAccess = useAuthStore((s) => !!s.user?.full_platform_access);
  const visible = filterVisibleMainNav(MAIN_NAV, hasFeature);
  const prevPathRef = useRef<string | null>(null);

  useEffect(() => {
    if (prevPathRef.current !== null && prevPathRef.current !== location.pathname) {
      onClose();
    }
    prevPathRef.current = location.pathname;
  }, [location.pathname, onClose]);

  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = prev;
    };
  }, [open]);

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.button
            type="button"
            aria-label="Close menu"
            className="fixed inset-0 z-[60] bg-black/40 lg:hidden"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.aside
            initial={{ x: '-100%' }}
            animate={{ x: 0 }}
            exit={{ x: '-100%' }}
            transition={{ type: 'spring', stiffness: 320, damping: 30 }}
            className="fixed left-0 top-0 z-[70] flex h-full w-[min(100vw,20rem)] flex-col bg-white shadow-xl dark:bg-gray-900 dark:border-r dark:border-gray-700 lg:hidden"
          >
            <div className="flex h-16 items-center justify-between border-b border-gray-200 px-4 dark:border-gray-700">
              <span className="text-sm font-semibold text-gray-900 dark:text-white">Menu</span>
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg p-2 text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800"
                aria-label="Close"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
              {loading ? (
                <div className="space-y-1">
                  <p className="px-3 pb-2 text-[11px] font-medium uppercase tracking-wide text-gray-400">Quick links</p>
                  {FALLBACK_LINKS.map((l) => (
                    <NavLink
                      key={l.href}
                      to={l.href}
                      end={l.href === '/'}
                      className={({ isActive }) =>
                        cn(
                          'block rounded-xl px-3 py-2.5 text-sm font-medium',
                          isActive
                            ? 'bg-primary-500/15 text-primary-800 dark:text-primary-200'
                            : 'text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-gray-800',
                        )
                      }
                    >
                      {l.name}
                    </NavLink>
                  ))}
                </div>
              ) : (
                visible.map((item) => <MobileNavBlock key={item.name} item={item} />)
              )}
              {!loading && fullPlatformAccess && (
                <div className="mt-4 border-t border-gray-200 pt-4 dark:border-gray-700">
                  <NavLink
                    to="/admin"
                    className={({ isActive }) =>
                      cn(
                        'flex items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-medium',
                        isActive
                          ? 'bg-amber-500/15 text-amber-900 dark:text-amber-200'
                          : 'text-amber-800 dark:text-amber-300',
                      )
                    }
                  >
                    <Shield className="h-4 w-4 shrink-0" />
                    Platform admin
                  </NavLink>
                </div>
              )}
            </nav>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

function MobileNavBlock({ item }: { item: MainNavItem }) {
  if (!item.children?.length) {
    return (
      <NavLink
        to={item.href}
        end={item.href === '/'}
        className={({ isActive }) =>
          cn(
            'flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium',
            isActive
              ? 'bg-primary-500/15 text-primary-800 dark:text-primary-200'
              : 'text-gray-700 hover:bg-gray-100 dark:text-gray-200 dark:hover:bg-gray-800',
          )
        }
      >
        <item.icon className="h-5 w-5 shrink-0 text-gray-500" />
        {item.name}
      </NavLink>
    );
  }

  return (
    <div className="space-y-1">
      <p className="px-3 pt-2 text-[11px] font-semibold uppercase tracking-wide text-gray-400">{item.name}</p>
      {item.children.map((child) => (
        <NavLink
          key={child.href}
          to={child.href}
          end
          className={({ isActive }) =>
            cn(
              'ml-2 flex items-center gap-2 rounded-xl border-l-2 border-primary-200 py-2 pl-3 text-sm font-medium dark:border-primary-800',
              isActive
                ? 'border-primary-500 bg-primary-500/10 text-primary-800 dark:text-primary-200'
                : 'border-transparent text-gray-600 hover:bg-gray-50 dark:text-gray-300 dark:hover:bg-gray-800/80',
            )
          }
        >
          <child.icon className="h-4 w-4 shrink-0" />
          {child.name}
        </NavLink>
      ))}
    </div>
  );
}
