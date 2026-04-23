import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import Sidebar from './Sidebar';
import Header from './Header';
import MobileNavDrawer from './MobileNavDrawer';
import { useAuthStore } from '../../store/authStore';
import { authApi } from '../../services/api';
import { clearPlanFeaturesCache } from '../../hooks/usePlanFeatures';
import type { User } from '../../types';
import {
  mergeUserAfterHostedCheckout,
  POST_CHECKOUT_PLAN_KEY,
  clearPendingCheckoutPlanSlug,
} from '../../utils/checkoutPlanMerge';

export default function Layout() {
  const location = useLocation();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const closeMobileNav = useCallback(() => setMobileNavOpen(false), []);
  const openMobileNav = useCallback(() => setMobileNavOpen(true), []);

  // Refresh profile on app load. Must merge pending checkout plan — raw getMe() can still be "free"
  // before the Stripe webhook, and would otherwise overwrite CheckoutSuccess and send users to onboarding.
  useEffect(() => {
    if (!useAuthStore.getState().isAuthenticated) return;
    authApi
      .getMe()
      .then(({ data }) => {
        if (!data) return;
        let pending: string | null = null;
        try {
          pending = sessionStorage.getItem(POST_CHECKOUT_PLAN_KEY);
        } catch {
          pending = null;
        }
        const merged = mergeUserAfterHostedCheckout(data as User, pending);
        useAuthStore.getState().updateUser(merged);
        clearPlanFeaturesCache();
        const server = (data.subscription_plan ?? 'free').toLowerCase();
        const want = (pending ?? '').trim().toLowerCase();
        if (server !== 'free') {
          clearPendingCheckoutPlanSlug();
        } else if (want && server === want) {
          clearPendingCheckoutPlanSlug();
        }
      })
      .catch(() => {});
  }, []);

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50 dark:bg-gray-900 text-gray-900 dark:text-white">
      <a href="#main-content" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:p-3 focus:bg-primary-600 focus:text-white focus:rounded-br-lg">
        Skip to content
      </a>
      <Sidebar />
      <MobileNavDrawer open={mobileNavOpen} onClose={closeMobileNav} />
      <div className="flex flex-1 flex-col overflow-hidden">
        <Header onMenuClick={openMobileNav} />
        <main id="main-content" className="flex-1 overflow-y-auto p-6 mesh-gradient dark:bg-gray-900 text-gray-900 dark:text-white relative z-0">
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.25, ease: 'easeOut' }}
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
    </div>
  );
}
