import './styles/website.css';
import './styles/v5.css';
import './styles/demo.css';
import WebsiteFooter from './components/WebsiteFooter';
import DemoPageHeader from './components/DemoPageHeader';
import { useMarketingLightDocument } from './hooks/useMarketingLightDocument';

interface DemoLayoutProps {
  children: React.ReactNode;
}

export default function DemoLayout({ children }: DemoLayoutProps) {
  useMarketingLightDocument();

  return (
    <div className="website-root website-v5 website-v5-demo ws-mesh-bg">
      <DemoPageHeader />
      <div className="ws-content-wrap">
        <main className="v5-demo-main">{children}</main>
        <WebsiteFooter />
      </div>
    </div>
  );
}
