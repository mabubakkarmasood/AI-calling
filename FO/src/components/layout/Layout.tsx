import { useEffect } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import Sidebar from './Sidebar';
import Header from './Header';
import { useAuthStore } from '../../store/authStore';
import { authApi } from '../../services/api';
import { clearPlanFeaturesCache } from '../../hooks/usePlanFeatures';

export default function Layout() {
  const location = useLocation();

  // Refresh profile (e.g. full_platform_access) on app load so sidebar matches server without re-login
  useEffect(() => {
    if (!useAuthStore.getState().isAuthenticated) return;
    authApi
      .getMe()
      .then(({ data }) => {
        useAuthStore.getState().updateUser(data);
        clearPlanFeaturesCache();
      })
      .catch(() => {});
  }, []);

  return (
    <div className="flex h-screen overflow-hidden bg-gray-50 dark:bg-gray-900 text-gray-900 dark:text-white">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <Header />
        <main className="flex-1 overflow-y-auto p-6 mesh-gradient dark:bg-gray-900 text-gray-900 dark:text-white relative z-0">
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
