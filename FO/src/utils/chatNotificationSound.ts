const SOUND_ENABLED_KEY = 'chat_records_sound_enabled';
const NOTIFICATION_SRC = '/sounds/message-notification.wav';

let notificationAudio: HTMLAudioElement | null = null;

export function isChatNotificationSoundEnabled(): boolean {
  try {
    const raw = localStorage.getItem(SOUND_ENABLED_KEY);
    return raw !== 'false';
  } catch {
    return true;
  }
}

export function setChatNotificationSoundEnabled(enabled: boolean): void {
  try {
    localStorage.setItem(SOUND_ENABLED_KEY, enabled ? 'true' : 'false');
  } catch {
    /* ignore */
  }
}

function getNotificationAudio(): HTMLAudioElement {
  if (!notificationAudio) {
    notificationAudio = new Audio(NOTIFICATION_SRC);
    notificationAudio.preload = 'auto';
    notificationAudio.volume = 1;
  }
  return notificationAudio;
}

/** Prime the audio element after a user gesture (Sound on button). */
export function unlockChatNotificationSound(): void {
  try {
    getNotificationAudio().load();
  } catch {
    /* ignore */
  }
}

/** Phone-style message chime (tri-tone WAV in /public/sounds). */
export function playChatNotificationSound(): void {
  if (!isChatNotificationSoundEnabled()) return;
  try {
    const audio = getNotificationAudio();
    audio.currentTime = 0;
    void audio.play().catch(() => {
      /* autoplay blocked */
    });
  } catch {
    /* ignore */
  }
}
