import { useCallback, useEffect, useRef } from 'react';

const NEAR_BOTTOM_PX = 96;

/**
 * Chat message list scroll: auto-follow new messages only when user is already at the bottom.
 */
export function useChatScroll(messageCount: number) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const stickToBottomRef = useRef(true);
  const prevCountRef = useRef(0);

  const isNearBottom = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return true;
    return el.scrollHeight - el.scrollTop - el.clientHeight <= NEAR_BOTTOM_PX;
  }, []);

  const scrollToBottom = useCallback((behavior: ScrollBehavior = 'auto') => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior });
  }, []);

  const onScroll = useCallback(() => {
    stickToBottomRef.current = isNearBottom();
  }, [isNearBottom]);

  useEffect(() => {
    if (messageCount <= 0) {
      prevCountRef.current = 0;
      return;
    }
    const isFirstLoad = prevCountRef.current === 0;
    if (isFirstLoad || stickToBottomRef.current) {
      requestAnimationFrame(() => scrollToBottom(isFirstLoad ? 'auto' : 'auto'));
    }
    prevCountRef.current = messageCount;
  }, [messageCount, scrollToBottom]);

  const forceScrollToBottom = useCallback(() => {
    stickToBottomRef.current = true;
    requestAnimationFrame(() => scrollToBottom('smooth'));
  }, [scrollToBottom]);

  return { scrollRef, onScroll, forceScrollToBottom };
}
