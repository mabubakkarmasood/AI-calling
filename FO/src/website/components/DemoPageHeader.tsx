import { ArrowLeft, Sparkles } from 'lucide-react';
import { Link } from 'react-router-dom';
import WebsiteLogo from './WebsiteLogo';

export default function DemoPageHeader() {
  return (
    <header className="v5-demo-header">
      <div className="v5-demo-header__inner mx-auto max-w-7xl px-4 sm:px-6">
        <Link to="/" className="v5-demo-header__back">
          <ArrowLeft className="h-4 w-4" />
          <span>Back to site</span>
        </Link>

        <WebsiteLogo className="v5-demo-header__logo" />

        <div className="v5-demo-header__badge">
          <Sparkles className="h-3.5 w-3.5" />
          <span>Live demo</span>
        </div>
      </div>
    </header>
  );
}
