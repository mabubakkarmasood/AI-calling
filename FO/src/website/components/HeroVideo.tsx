const HERO_VIDEO_SRC = '/agent-robo/hero-video.mp4?v=2';

export default function HeroVideo() {
  return (
    <div className="ws-hero-video-bg" aria-hidden>
      <video
        className="ws-hero-video-bg__media"
        src={HERO_VIDEO_SRC}
        autoPlay
        muted
        loop
        playsInline
        preload="auto"
      />
      <div className="ws-hero-video-bg__overlay" />
    </div>
  );
}
