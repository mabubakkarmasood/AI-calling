import { motion, type HTMLMotionProps } from 'framer-motion';
import { cn } from '../../lib/utils';

interface AnimatedCardProps extends HTMLMotionProps<'div'> {
  delay?: number;
  hover?: boolean;
  className?: string;
  children: React.ReactNode;
}

export default function AnimatedCard({ delay = 0, hover = true, className, children, ...props }: AnimatedCardProps) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay, duration: 0.4, ease: 'easeOut' }}
      whileHover={hover ? { y: -2, transition: { duration: 0.2 } } : undefined}
      className={cn('card', className)}
      {...props}
    >
      {children}
    </motion.div>
  );
}
