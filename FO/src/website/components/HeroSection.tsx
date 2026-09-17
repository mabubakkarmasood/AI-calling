import GlassPillButton from './GlassPillButton';
import HeroFeatureStrip from './HeroFeatureStrip';
import HeroVideo from './HeroVideo';

export default function HeroSection() {
  return (
    <section id="about" className="ws-hero ws-section relative overflow-hidden">
      <HeroVideo />

      <div className="relative z-10 mx-auto max-w-7xl px-4 pb-16 pt-16 sm:px-6 sm:pt-20 lg:pb-24 lg:pt-28">
        <div className="max-w-xl text-center lg:text-left">
          <h1 className="ws-serif-title text-4xl font-normal leading-[1.15] tracking-tight sm:text-5xl lg:text-[3.25rem]">
            Unleash your{' '}
            <span className="italic text-white/95">conversations</span>
          </h1>
          <p className="ws-text-muted mx-auto mt-6 max-w-lg text-base leading-relaxed sm:text-lg lg:mx-0">
            Enterprise AI calling, WhatsApp commerce, and intelligent campaigns — one platform for teams that scale globally.
          </p>
          <div className="mt-10 flex flex-col items-center gap-4 sm:flex-row lg:justify-start">
            <GlassPillButton href="/register">Try Advancall now</GlassPillButton>
            <GlassPillButton href="/login" variant="glass">
              Log in
            </GlassPillButton>
          </div>
        </div>

        <HeroFeatureStrip />
      </div>
    </section>
  );
}
