"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useCurrentUser } from "@/lib/auth/use-current-user";
import {
  ConversationRequestError,
  fetchConversations,
} from "@/lib/conversations-client";

const UnreadContext = createContext(false);
export const useUnreadChats = () => useContext(UnreadContext);

/** One poll shared by the desktop and mobile navigation. */
export function UnreadChatsProvider({ children }: { children: ReactNode }) {
  const user = useCurrentUser();
  const userId = user.status === "signed-in" ? user.user.id : null;
  const [unread, setUnread] = useState(false);

  useEffect(() => {
    if (!userId) return;
    let active = true;
    let busy = false;
    let pending = false;
    async function refresh() {
      if (!active || document.visibilityState !== "visible") return;
      if (busy) {
        pending = true;
        return;
      }
      busy = true;
      try {
        const chats = await fetchConversations();
        if (active) setUnread(chats.some((chat) => chat.has_unread));
      } catch (error) {
        // Keep the last known state through temporary network errors.
        if (
          active &&
          error instanceof ConversationRequestError &&
          [401, 403].includes(error.status)
        )
          setUnread(false);
      } finally {
        busy = false;
        if (active && pending) {
          pending = false;
          void refresh();
        }
      }
    }
    const update = () => {
      void refresh();
    };
    update();
    const timer = setInterval(update, 10000);
    window.addEventListener("marketplace:chat-read", update);
    window.addEventListener("focus", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener("marketplace:chat-read", update);
      window.removeEventListener("focus", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, [userId]);

  return (
    <UnreadContext.Provider value={Boolean(userId) && unread}>
      {children}
    </UnreadContext.Provider>
  );
}
