/** Full-width rule with vertical breathing room between major home sections. */
export default function WebsiteSectionDivider() {
  return (
    <div className="ws-section-divider mx-auto max-w-7xl px-4 sm:px-6" aria-hidden>
      <hr className="ws-section-divider__rule" />
    </div>
  );
}
