export type EmbedAvatarId =
  | 'robot_classic'
  | 'robot_wave'
  | 'robot_support'
  | 'robot_business'
  | 'robot_excited'
  | 'robot_thinking';

export const DEFAULT_EMBED_AVATAR: EmbedAvatarId = 'robot_wave';

export const EMBED_AVATAR_OPTIONS: {
  id: EmbedAvatarId;
  name: string;
  description: string;
}[] = [
  { id: 'robot_classic', name: 'Classic', description: 'Friendly idle bot — matches your reference' },
  { id: 'robot_wave', name: 'Wave Hi', description: 'Waves hello to invite visitors to chat' },
  { id: 'robot_support', name: 'Support', description: 'Headset agent ready to help' },
  { id: 'robot_business', name: 'Business', description: 'Professional bot with badge' },
  { id: 'robot_excited', name: 'Excited', description: 'Cheerful bot with arms up' },
  { id: 'robot_thinking', name: 'Thinking', description: 'Thoughtful pose while visitors decide' },
];

export function normalizeEmbedAvatarId(value: string | null | undefined): EmbedAvatarId {
  const found = EMBED_AVATAR_OPTIONS.find((a) => a.id === value);
  return found?.id ?? DEFAULT_EMBED_AVATAR;
}
