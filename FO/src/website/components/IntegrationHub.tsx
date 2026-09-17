import { useEffect, useRef, useState } from 'react';
import { motion, useInView } from 'framer-motion';
import {
  Building2,
  Globe,
  Layers,
  Mail,
  MessageCircle,
  Target,
  type LucideIcon,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { integrations } from '../data/homeContent';

const iconMap: Record<string, LucideIcon> = {
  'Meta WhatsApp': MessageCircle,
  Google: Globe,
  Zoho: Building2,
  HubSpot: Target,
  Salesforce: Layers,
  SendGrid: Mail,
};

const CYCLE_MS = 2800;

function nodePosition(index: number, total: number) {
  const angle = (index / total) * Math.PI * 2 - Math.PI / 2;
  const radius = 42;
  return {
    x: 50 + radius * Math.cos(angle),
    y: 50 + radius * Math.sin(angle),
  };
}

export default function IntegrationHub() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  const hubRef = useRef<HTMLDivElement>(null);
  const inView = useInView(hubRef, { once: true, margin: '-80px' });

  useEffect(() => {
    if (paused) return undefined;
    const timer = window.setInterval(() => {
      setActive((i) => (i + 1) % integrations.length);
    }, CYCLE_MS);
    return () => window.clearInterval(timer);
  }, [paused]);

  return (
    <div
      ref={hubRef}
      className="ws-integration-hub"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
    >
      <div className="ws-integration-hub__aura" aria-hidden />
      <div className="ws-integration-hub__ring ws-integration-hub__ring--outer" aria-hidden />
      <div className="ws-integration-hub__ring ws-integration-hub__ring--inner" aria-hidden />

      <svg className="ws-integration-hub__svg" viewBox="0 0 100 100" aria-hidden>
        {integrations.map((name, index) => {
          const { x, y } = nodePosition(index, integrations.length);
          const isActive = index === active;
          return (
            <line
              key={name}
              x1="50"
              y1="50"
              x2={x}
              y2={y}
              className={cn(
                'ws-integration-hub__line',
                isActive && 'ws-integration-hub__line--active',
              )}
            />
          );
        })}
      </svg>

      <div className="ws-integration-hub__center-wrap">
        <motion.div
          className="ws-integration-hub__center"
          initial={{ opacity: 0, scale: 0.85 }}
          animate={inView ? { opacity: 1, scale: 1 } : {}}
          transition={{ type: 'spring', stiffness: 260, damping: 24, delay: 0.15 }}
        >
          <span className="ws-integration-hub__center-mark">A</span>
          <span className="ws-integration-hub__center-label">Advancall</span>
          <span className="ws-integration-hub__center-sub">Connected hub</span>
        </motion.div>
      </div>

      {integrations.map((name, index) => {
        const Icon = iconMap[name] || Globe;
        const { x, y } = nodePosition(index, integrations.length);
        const isActive = index === active;

        return (
          <motion.button
            key={name}
            type="button"
            className={cn(
              'ws-integration-hub__node',
              isActive && 'ws-integration-hub__node--active',
            )}
            style={{
              left: `${x}%`,
              top: `${y}%`,
              animationDelay: `${index * 0.35}s`,
            }}
            initial={{ opacity: 0, scale: 0.75 }}
            animate={inView ? { opacity: 1, scale: 1 } : {}}
            transition={{
              type: 'spring',
              stiffness: 280,
              damping: 22,
              delay: 0.2 + index * 0.08,
            }}
            onClick={() => setActive(index)}
            aria-label={`Highlight ${name} integration`}
            aria-pressed={isActive}
          >
            <span className="ws-integration-hub__node-glow" aria-hidden />
            <span className="ws-integration-hub__node-icon">
              <Icon className="h-4 w-4" strokeWidth={1.75} />
            </span>
            <span className="ws-integration-hub__node-name">{name}</span>
          </motion.button>
        );
      })}
    </div>
  );
}
