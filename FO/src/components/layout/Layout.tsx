import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import Sidebar from './Sidebar';
import Header from './Header';
import MobileNavDrawer from './MobileNavDrawer';
import { useAuthStore } from '../../store/authStore';
import { authApi } from '../../services/api';
import { clearPlanFeaturesCache } from '../../hooks/usePlanFeatures';
import type { User } from '../../types';
import { clearPendingCheckoutPlanSlug } from '../../utils/checkoutPlanMerge';
import { requiresPackageSelection } from '../../utils/subscriptionAccess';

export default function Layout() {
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const closeMobileNav = useCallback(() => setMobileNavOpen(false), []);
  const openMobileNav = useCallback(() => setMobileNavOpen(true), []);

  // Refresh profile from the server — the only authoritative source of subscription_plan.
  // Re-fetch on mount and when the tab regains focus (e.g. admin revoked access while user was logged in).
  useEffect(() => {
    if (!useAuthStore.getState().isAuthenticated) return;

    const refreshProfile = () => {
      authApi
        .getMe()
        .then(({ data }) => {
          if (!data) return;
          useAuthStore.getState().updateUser(data as User);
          clearPlanFeaturesCache();
          clearPendingCheckoutPlanSlug();
          if (requiresPackageSelection(data as User)) {
            navigate('/onboarding', { replace: true });
          }
        })
        .catch(() => {});
    };

    refreshProfile();
    window.addEventListener('focus', refreshProfile);
    return () => window.removeEventListener('focus', refreshProfile);
  }, [navigate]);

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
