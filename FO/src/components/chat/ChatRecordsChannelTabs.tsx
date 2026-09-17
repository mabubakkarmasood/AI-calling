import { Globe, Phone } from 'lucide-react';
import { cn } from '../../lib/utils';

export type ChatRecordsChannel = 'whatsapp' | 'website';

type Props = {
  active: ChatRecordsChannel;
  onChange: (channel: ChatRecordsChannel) => void;
  whatsappTotal: number;
  websiteTotal: number;
  websiteDisabled?: boolean;
};

export default function ChatRecordsChannelTabs({
  active,
  onChange,
  whatsappTotal,
  websiteTotal,
  websiteDisabled,
}: Props) {
  const tabClass = (channel: ChatRecordsChannel) =>
    cn(
      'inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 -mb-px transition-colors',
      active === channel
        ? 'border-primary-500 text-primary-600 dark:text-primary-400'
        : 'border-transparent text-gray-500 hover:text-gray-700 dark:hover:text-gray-300',
      channel === 'website' && websiteDisabled && 'opacity-50 cursor-not-allowed',
    );

  return (
    <div className="flex gap-1 border-b border-gray-200 dark:border-gray-700">
      <button
        type="button"
        className={tabClass('whatsapp')}
        onClick={() => onChange('whatsapp')}
      >
        <Phone className="w-4 h-4 text-emerald-500" />
        WhatsApp
        <span className="text-xs font-normal text-gray-400">({whatsappTotal.toLocaleString()})</span>
      </button>
      <button
        type="button"
        className={tabClass('website')}
        disabled={websiteDisabled}
        title={websiteDisabled ? 'Number search applies to WhatsApp only' : undefined}
        onClick={() => {
          if (!websiteDisabled) onChange('website');
        }}
      >
        <Globe className="w-4 h-4 text-primary-500" />
        Website
        <span className="text-xs font-normal text-gray-400">({websiteTotal.toLocaleString()})</span>
      </button>
    </div>
  );
}
