import { motion } from 'framer-motion';

interface LoadingSpinnerProps {
  text?: string;
  size?: 'sm' | 'md' | 'lg';
}

export default function LoadingSpinner({ text = 'Loading...', size = 'md' }: LoadingSpinnerProps) {
  const sizes = {
    sm: 'w-6 h-6',
    md: 'w-10 h-10',
    lg: 'w-14 h-14',
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="flex flex-col items-center justify-center h-64 gap-3"
    >
      <div className="relative">
        <div className={`${sizes[size]} border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin`} />
        <div
          className={`absolute inset-0 ${sizes[size]} border-4 border-transparent border-b-purple-400/50 rounded-full animate-spin`}
          style={{ animationDirection: 'reverse', animationDuration: '1.5s' }}
        />
      </div>
      {text && (
        <p className="text-sm text-gray-400 animate-pulse-soft">{text}</p>
      )}
    </motion.div>
  );
}
