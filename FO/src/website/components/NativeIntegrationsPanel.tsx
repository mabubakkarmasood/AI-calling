import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { nativeIntegrations } from '../data/homeContent';
import { integrationsNavHref } from '../data/integrationsContent';

type NativeIntegrationsPanelProps = {
  /** In-page anchor id (only one should be `native-integrations` for nav hash). */
  anchorId?: string;
};

export default function NativeIntegrationsPanel({
  anchorId = 'native-integrations',
}: NativeIntegrationsPanelProps) {
  const integrationsHref = integrationsNavHref.main;

  return (
    <div id={anchorId} className="ws-native-integrations-panel">
      <div className="ws-native-integrations__head">
        <div className="ws-native-integrations__title-row">
          <h2 className="text-xl font-bold sm:text-2xl">Native Integrations</h2>
          <Link to={integrationsHref} className="ws-native-integrations__link">
            View all integrations
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
        <p className="ws-native-integrations__sub mt-1.5 text-sm sm:text-base">
          Connect your favorite tools and keep everything in sync.
        </p>
      </div>

      <div className="ws-native-integration-grid">
        {nativeIntegrations.map((item) => (
          <div
            key={item.name}
            className="ws-native-integration-card"
            style={{ '--int-color': item.color } as React.CSSProperties}
          >
              <span className="ws-native-integration-card__logo">
                <img src={item.logo} alt="" />
              </span>
            <div>
              <strong>{item.name}</strong>
              <small>{item.desc}</small>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
