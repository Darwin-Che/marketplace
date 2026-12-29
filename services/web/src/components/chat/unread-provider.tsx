"use client";

import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { useCurrentUser } from "@/lib/auth/use-current-user";
import { chatSocket } from "@/lib/chat-socket";
import {
  ConversationRequestError,
  fetchConversations,
  type ConversationSummary,
} from "@/lib/conversations-client";

type Inbox = {
  userId: string | null;
  loading: boolean;
  error: string;
  chats: ConversationSummary[];
};
const InboxContext = createContext<Inbox | null>(null);
export function useInbox() {
  const inbox = useContext(InboxContext);
  if (!inbox) throw new Error("Missing UnreadChatsProvider");
  return inbox;
}
export function useUnreadChats() {
  return useInbox().chats.some((chat) => chat.has_unread);
}
export function refreshInbox() {
  window.dispatchEvent(new Event("marketplace:refresh-inbox"));
}

export function UnreadChatsProvider({ children }: { children: ReactNode }) {
  const user = useCurrentUser();
  const userId = user.status === "signed-in" ? user.user.id : null;
  const [inbox, setInbox] = useState<Inbox | null>(null);
  useEffect(() => {
    if (!userId) return;
    const socket = chatSocket();
    let active = true;
    let busy = false;
    let pending = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    async function refresh() {
      if (!active || document.visibilityState !== "visible") return;
      if (busy) {
        pending = true;
        return;
      }
      busy = true;
      clearTimeout(retry);
      try {
        const chats = await fetchConversations();
        if (active) setInbox({ userId, chats, error: "", loading: false });
      } catch (error) {
        if (!active) return;
        if (
          error instanceof ConversationRequestError &&
          [401, 403].includes(error.status)
        ) {
          socket.disconnect();
          setInbox({ userId: null, chats: [], loading: false, error: "" });
          return;
        }
        setInbox((prev) => ({
          userId,
          chats: prev?.userId === userId ? prev.chats : [],
          loading: false,
          error: "Your chats couldn’t be refreshed. Please try again.",
        }));
        retry = setTimeout(update, 5000);
      } finally {
        busy = false;
        if (active && pending) {
          pending = false;
          void refresh();
        }
      }
    }
    function update() {
      void refresh();
    }
    socket.on("connect", update);
    socket.on("message.created", update);
    socket.connect();
    update();
    // Keep REST available during outages, without polling a healthy connection.
    const fallback = setInterval(() => {
      if (!socket.connected) update();
    }, 10000);
    window.addEventListener("marketplace:refresh-inbox", update);
    window.addEventListener("marketplace:chat-read", update);
    window.addEventListener("focus", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      active = false;
      clearTimeout(retry);
      clearInterval(fallback);
      socket.off("connect", update);
      socket.off("message.created", update);
      socket.disconnect();
      window.removeEventListener("marketplace:refresh-inbox", update);
      window.removeEventListener("marketplace:chat-read", update);
      window.removeEventListener("focus", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, [userId]);

  const value =
    userId && inbox
      ? inbox
      : { userId, loading: user.status !== "guest", chats: [], error: "" };
  return (
    <InboxContext.Provider value={value}>{children}</InboxContext.Provider>
  );
}
