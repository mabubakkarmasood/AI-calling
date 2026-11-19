/** Common IANA timezones for appointment booking (Default timezone). */
export const APPOINTMENT_TIMEZONE_OPTIONS: { value: string; label: string }[] = [
  { value: 'UTC', label: 'UTC — Coordinated Universal Time' },
  { value: 'America/New_York', label: 'America/New_York — US Eastern (EST/EDT)' },
  { value: 'America/Chicago', label: 'America/Chicago — US Central (CST/CDT)' },
  { value: 'America/Denver', label: 'America/Denver — US Mountain (MST/MDT)' },
  { value: 'America/Los_Angeles', label: 'America/Los_Angeles — US Pacific (PST/PDT)' },
  { value: 'Europe/London', label: 'Europe/London — UK (GMT/BST)' },
  { value: 'Europe/Paris', label: 'Europe/Paris — Central Europe (CET/CEST)' },
  { value: 'Asia/Dubai', label: 'Asia/Dubai — Gulf (GST)' },
  { value: 'Asia/Karachi', label: 'Asia/Karachi — Pakistan (PKT)' },
  { value: 'Asia/Kolkata', label: 'Asia/Kolkata — India (IST)' },
  { value: 'Asia/Singapore', label: 'Asia/Singapore — Singapore (SGT)' },
  { value: 'Asia/Tokyo', label: 'Asia/Tokyo — Japan (JST)' },
  { value: 'Australia/Sydney', label: 'Australia/Sydney — Sydney (AEST/AEDT)' },
];

export function isValidIanaTimezone(tz: string): boolean {
  const id = (tz || '').trim();
  if (!id) return false;
  try {
    Intl.DateTimeFormat(undefined, { timeZone: id });
    return true;
  } catch {
    return false;
  }
}

export function timezoneSelectOptions(savedTz: string): { value: string; label: string }[] {
  const id = (savedTz || 'UTC').trim() || 'UTC';
  const base = [...APPOINTMENT_TIMEZONE_OPTIONS];
  if (!base.some((o) => o.value === id)) {
    base.unshift({ value: id, label: `${id} (saved)` });
  }
  return base;
}

export function formatBusinessDateTime(tz: string, at: Date = new Date()): string {
  const zone = (tz || 'UTC').trim() || 'UTC';
  if (!isValidIanaTimezone(zone)) {
    return 'Invalid timezone — pick a valid region from the list';
  }
  return new Intl.DateTimeFormat('en-US', {
    timeZone: zone,
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    second: '2-digit',
    hour12: true,
    timeZoneName: 'short',
  }).format(at);
}
