import FeatureCarousel from './FeatureCarousel';

export default function FeaturesSection() {
  return (
    <section id="features" className="ws-section px-4 py-14 sm:px-6 lg:py-20">
      <div className="mx-auto max-w-7xl">
        <div className="mb-12 text-center sm:mb-16">
          <h2 className="text-3xl font-bold sm:text-4xl lg:text-5xl">
            Everything you need to <span className="ws-gradient-text">scale conversations</span>
          </h2>
          <p className="ws-text-muted mx-auto mt-4 max-w-2xl text-lg">
            Eight powerful modules — voice, chat, campaigns, and intelligence — in one cohesive platform.
          </p>
        </div>

        <FeatureCarousel />
      </div>
    </section>
  );
}
