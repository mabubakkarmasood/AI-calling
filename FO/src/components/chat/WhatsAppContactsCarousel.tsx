import ContactsCarousel from './ContactsCarousel';
import type { ChatProjectContact } from '../../types';

type Props = {
  contacts: ChatProjectContact[];
  selectedPhone: string | null;
  onSelect: (phone: string | null) => void;
};

export default function WhatsAppContactsCarousel({ contacts, selectedPhone, onSelect }: Props) {
  const items = contacts.map((c) => ({
    id: c.id,
    label: c.phone_e164,
    value: c.phone_e164,
  }));

  return (
    <ContactsCarousel
      title="WhatsApp numbers"
      emptyMessage="No WhatsApp numbers saved yet — they appear after the first message."
      items={items}
      selectedValue={selectedPhone}
      onSelect={onSelect}
      activeClassName="border-emerald-400 bg-emerald-50 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300"
    />
  );
}
