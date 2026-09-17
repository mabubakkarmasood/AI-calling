import { motion, useInView } from 'framer-motion';
import { useRef } from 'react';
import { Link2, Radio, ShieldCheck } from 'lucide-react';
import IntegrationHub from './IntegrationHub';

const highlights = [
  { icon: Link2, label: 'REST APIs & webhooks' },
  { icon: ShieldCheck, label: 'OAuth CRM sync' },
  { icon: Radio, label: 'Real-time voice streams' },
];

export default function IntegrationsSection() {
  const copyRef = useRef<HTMLDivElement>(null);
  const inView = useInView(copyRef, { once: true, margin: '-60px' });

  return (
    <section id="integrations" className="ws-section px-4 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-7xl">
        <div className="grid items-center gap-12 lg:grid-cols-2 lg:gap-16">
          <div ref={copyRef}>
            <motion.h2
              className="text-3xl font-bold sm:text-4xl"
              initial={{ opacity: 0, y: 24 }}
              animate={inView ? { opacity: 1, y: 0 } : {}}
              transition={{ duration: 0.5 }}
            >
              Integrations & <span className="ws-gradient-text">APIs</span>
            </motion.h2>
            <motion.p
              className="ws-text-muted mt-4 text-lg leading-relaxed"
              initial={{ opacity: 0, y: 20 }}
              animate={inView ? { opacity: 1, y: 0 } : {}}
              transition={{ duration: 0.5, delay: 0.08 }}
            >
              Connect your stack in minutes. REST APIs, webhooks, OAuth CRM sync, and real-time voice
              streams — built for developers and ops teams alike.
            </motion.p>

            <ul className="mt-8 space-y-3">
              {highlights.map(({ icon: Icon, label }, index) => (
                <motion.li
                  key={label}
                  className="ws-integration-highlight flex items-center gap-3 rounded-xl px-4 py-3"
                  initial={{ opacity: 0, x: -16 }}
                  animate={inView ? { opacity: 1, x: 0 } : {}}
                  transition={{ duration: 0.45, delay: 0.15 + index * 0.08 }}
                >
                  <span className="ws-integration-highlight__icon">
                    <Icon className="h-4 w-4" strokeWidth={1.75} />
                  </span>
                  <span className="text-sm font-medium">{label}</span>
                </motion.li>
              ))}
            </ul>
          </div>

          <motion.div
            initial={{ opacity: 0, y: 28 }}
            animate={inView ? { opacity: 1, y: 0 } : {}}
            transition={{ duration: 0.55, delay: 0.12 }}
          >
            <IntegrationHub />
          </motion.div>
        </div>
      </div>
    </section>
  );
}
