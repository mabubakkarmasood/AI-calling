import { cn } from '../../lib/utils';

interface GlassCardProps {
  children: React.ReactNode;
  className?: string;
  strong?: boolean;
}

export default function GlassCard({ children, className, strong }: GlassCardProps) {
  return (
    <div className={cn(strong ? 'ws-glass-strong rounded-2xl' : 'ws-glass rounded-2xl', className)}>
      {children}
    </div>
  );
}
