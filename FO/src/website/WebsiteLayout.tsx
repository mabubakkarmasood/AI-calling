import './styles/website.css';
import './styles/v5.css';
import NotificationBar from './components/NotificationBar';
import WebsiteHeader from './components/WebsiteHeader';
import WebsiteFooter from './components/WebsiteFooter';
import { useMarketingLightDocument } from './hooks/useMarketingLightDocument';

interface WebsiteLayoutProps {
  children: React.ReactNode;
}

/** Main marketing site shell (header, footer, shared styles). */
export default function WebsiteLayout({ children }: WebsiteLayoutProps) {
  useMarketingLightDocument();

  return (
    <div className="website-root website-v5 ws-mesh-bg">
      <div className="ws-content-wrap">
        <div className="ws-site-header-sticky">
          <NotificationBar />
          <WebsiteHeader />
        </div>
        <main>{children}</main>
        <WebsiteFooter />
      </div>
    </div>
  );
}
