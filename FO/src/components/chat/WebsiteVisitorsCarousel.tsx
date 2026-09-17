import ContactsCarousel from './ContactsCarousel';
import type { ChatWebsiteVisitor } from '../../types';

type Props = {
  visitors: ChatWebsiteVisitor[];
  selectedValue: string | null;
  onSelect: (value: string | null) => void;
};

/** Filter key: session_id when present, else conversation_id prefixed. */
export function websiteVisitorFilterKey(visitor: ChatWebsiteVisitor): string {
  if (visitor.session_id) return `session:${visitor.session_id}`;
  return `conv:${visitor.conversation_id}`;
}

export default function WebsiteVisitorsCarousel({ visitors, selectedValue, onSelect }: Props) {
  const items = visitors.map((v) => ({
    id: v.id,
    label: v.label,
    value: websiteVisitorFilterKey(v),
  }));

  return (
    <ContactsCarousel
      title="Website visitors"
      emptyMessage="No website visitors yet — they appear after the first embed chat."
      items={items}
      selectedValue={selectedValue}
      onSelect={onSelect}
      activeClassName="border-primary-400 bg-primary-50 text-primary-700 dark:bg-primary-900/30 dark:text-primary-300"
    />
  );
}

export function parseWebsiteVisitorFilter(value: string | null): {
  session_id?: string;
  conversation_id?: string;
} {
  if (!value) return {};
  if (value.startsWith('session:')) {
    return { session_id: value.slice('session:'.length) };
  }
  if (value.startsWith('conv:')) {
    return { conversation_id: value.slice('conv:'.length) };
  }
  return { session_id: value };
}
