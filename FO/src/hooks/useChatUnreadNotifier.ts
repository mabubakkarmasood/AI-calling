import { useEffect, useRef } from 'react';
import type { ChatConversation } from '../types';
import { playChatNotificationSound } from '../utils/chatNotificationSound';

function snapshotUnread(conversations: ChatConversation[]): Map<string, number> {
  return new Map(conversations.map((c) => [c.id, c.staff_unread_count || 0]));
}

function hasIncreasedUnread(prev: Map<string, number>, conversations: ChatConversation[]): boolean {
  for (const c of conversations) {
    const cur = c.staff_unread_count || 0;
    const was = prev.get(c.id);
    if (was === undefined) {
      if (cur > 0) return true;
      continue;
    }
    if (cur > was) return true;
  }
  return false;
}

/** Play a short chime when polling detects new staff-unread messages. */
export function useChatUnreadNotifier(conversations: ChatConversation[], enabled: boolean): void {
  const prevRef = useRef<Map<string, number> | null>(null);
  const seededRef = useRef(false);

  useEffect(() => {
    const snap = snapshotUnread(conversations);
    if (!seededRef.current) {
      seededRef.current = true;
      prevRef.current = snap;
      return;
    }
    const prev = prevRef.current;
    if (prev && enabled && hasIncreasedUnread(prev, conversations)) {
      playChatNotificationSound();
    }
    prevRef.current = snap;
  }, [conversations, enabled]);
}
