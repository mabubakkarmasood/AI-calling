import { CheckCircle2, MessageCircle, PhoneCall } from 'lucide-react';
import WebsiteGetStartedCta from './WebsiteGetStartedCta';
import { demoAgents } from '../data/demoAgents';

export default function DemoAgentProfiles() {
  return (
    <section className="v5-demo-profiles" aria-labelledby="v5-demo-profiles-title">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="v5-demo-profiles__head">
          <h2 id="v5-demo-profiles-title" className="v5-demo-profiles__title">
            Meet your <span className="ws-gradient-text">8 specialist agents</span>
          </h2>
          <p className="v5-demo-profiles__subtitle">
            Each agent is trained for a distinct job — from first touch to close, support, and
            executive reporting. Scroll to learn what every agent does, then try them live above.
          </p>
        </div>

        <div className="v5-demo-profiles__list">
          {demoAgents.map((agent, index) => (
            <article
              key={agent.id}
              id={`agent-${agent.id}`}
              className="v5-demo-profile"
              style={{ '--agent-color': agent.color } as React.CSSProperties}
            >
              <div className="v5-demo-profile__media">
                <img src={agent.photo} alt={agent.name} className="v5-demo-profile__photo" loading="lazy" />
                <div className="v5-demo-profile__badge">{agent.role}</div>
              </div>

              <div className="v5-demo-profile__body">
                <div className="v5-demo-profile__index">Agent {String(index + 1).padStart(2, '0')}</div>
                <h3 className="v5-demo-profile__name">{agent.name}</h3>
                <p className="v5-demo-profile__tagline">{agent.tagline}</p>
                <p className="v5-demo-profile__summary">{agent.summary}</p>

                <div className="v5-demo-profile__channels">
                  {agent.channels.map((channel) => (
                    <span key={channel} className="v5-demo-profile__channel">
                      {channel}
                    </span>
                  ))}
                </div>

                <ul className="v5-demo-profile__highlights">
                  {agent.highlights.map((item) => (
                    <li key={item}>
                      <CheckCircle2 className="v5-demo-profile__check" aria-hidden />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>

                <div className="v5-demo-profile__actions">
                  <a href="#live-demo" className="v5-demo-profile__cta v5-demo-profile__cta--primary">
                    <MessageCircle className="h-4 w-4" />
                    Try in chat
                  </a>
                  <a href="#live-demo" className="v5-demo-profile__cta v5-demo-profile__cta--secondary">
                    <PhoneCall className="h-4 w-4" />
                    Try live call
                  </a>
                </div>
              </div>
            </article>
          ))}
        </div>

        <WebsiteGetStartedCta />
      </div>
    </section>
  );
}
