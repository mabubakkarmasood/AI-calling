import { useWebsiteHashScroll } from '../hooks/useWebsiteHashScroll';
import WebsiteLayout from '../WebsiteLayout';
import HeroSection from '../components/HeroSection';
import LogoCarousel from '../components/LogoCarousel';
import AutomateScaleSection from '../components/AutomateScaleSection';
import McpRouterSection from '../components/McpRouterSection';
import WebsiteSectionDivider from '../components/WebsiteSectionDivider';
import LiveApiSections from '../components/LiveApiSections';
import PricingSection from '../components/PricingSection';
import ReviewsSection from '../components/ReviewsSection';
import FaqSection from '../components/FaqSection';

export default function WebsiteHome() {
  useWebsiteHashScroll();

  return (
    <WebsiteLayout>
      <HeroSection />
      <LogoCarousel />
      <AutomateScaleSection />
      <WebsiteSectionDivider />
      <McpRouterSection />
      <LiveApiSections />
      <PricingSection />
      <ReviewsSection />
      <FaqSection />
    </WebsiteLayout>
  );
}
