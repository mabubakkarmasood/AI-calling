import WebsiteLayout from '../WebsiteLayout';
import HeroSection from '../components/HeroSection';
import LogoCarousel from '../components/LogoCarousel';
import FeaturesSection from '../components/FeaturesSection';
import IntegrationsSection from '../components/IntegrationsSection';
import PricingSection from '../components/PricingSection';
import ReviewsSection from '../components/ReviewsSection';
import FaqSection from '../components/FaqSection';

export default function WebsiteHome() {
  return (
    <WebsiteLayout>
      <HeroSection />
      <LogoCarousel />
      <FeaturesSection />
      <IntegrationsSection />
      <PricingSection />
      <ReviewsSection />
      <FaqSection />
    </WebsiteLayout>
  );
}
