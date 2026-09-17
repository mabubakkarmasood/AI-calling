import './styles/website.css';
import NotificationBar from './components/NotificationBar';
import WebsiteHeader from './components/WebsiteHeader';
import WebsiteFooter from './components/WebsiteFooter';

interface WebsiteLayoutProps {
  children: React.ReactNode;
}

export default function WebsiteLayout({ children }: WebsiteLayoutProps) {
  return (
    <div className="website-root website-dark ws-mesh-bg">
      <div className="ws-bg-blobs" aria-hidden>
        <div className="ws-bg-blob-mid" />
      </div>
      <div className="ws-content-wrap">
        <NotificationBar />
        <WebsiteHeader />
        <main>{children}</main>
        <WebsiteFooter />
      </div>
    </div>
  );
}
