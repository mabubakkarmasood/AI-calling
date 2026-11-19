import NativeIntegrationsPanel from './NativeIntegrationsPanel';

/** Standalone section wrapper — main site uses the panel beside MCP instead. */
export default function NativeIntegrationsSection() {
  return (
    <section className="ws-section ws-native-integrations-section px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl">
        <NativeIntegrationsPanel />
      </div>
    </section>
  );
}
