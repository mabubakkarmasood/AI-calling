import McpRouterDiagram from './McpRouterDiagram';
import NativeIntegrationsPanel from './NativeIntegrationsPanel';

type McpRouterSectionProps = {
  sectionId?: string;
  integrationsAnchorId?: string;
  className?: string;
};

export default function McpRouterSection({
  sectionId = 'mcp',
  integrationsAnchorId = 'native-integrations',
  className = '',
}: McpRouterSectionProps) {
  return (
    <section
      id={sectionId}
      className={`ws-section ws-mcp-section px-4 pt-10 sm:px-6 lg:pt-12${className ? ` ${className}` : ''}`}
    >
      <div className="mx-auto max-w-7xl">
        <div className="ws-mcp-section__shell">
          <div className="ws-mcp-section__inner">
            <div className="ws-mcp-section__mcp">
              <McpRouterDiagram />
            </div>
            <div className="ws-mcp-section__divider" aria-hidden />
            <NativeIntegrationsPanel anchorId={integrationsAnchorId} />
          </div>
        </div>
      </div>
    </section>
  );
}
