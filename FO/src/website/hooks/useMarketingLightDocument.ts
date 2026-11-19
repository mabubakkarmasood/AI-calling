import { useEffect } from 'react';
import { useThemeStore } from '../../store/themeStore';

/** Marketing pages are always light; restore app theme when leaving the site shell. */
export function useMarketingLightDocument() {
  useEffect(() => {
    const html = document.documentElement;
    html.classList.remove('dark');
    return () => {
      if (useThemeStore.getState().theme === 'dark') {
        html.classList.add('dark');
      }
    };
  }, []);
}
