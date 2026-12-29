import { io, type Socket } from "socket.io-client";
import type { ChatMessage } from "./conversations-client";

type ChatSocket = Socket<{ "message.created": (message: ChatMessage) => void }>;
let socket: ChatSocket | undefined;

// Called only from browser effects. The root provider owns connect/disconnect.
export function chatSocket() {
  return (socket ??= io({
    path: "/api/conversations/socket.io",
    autoConnect: false,
    withCredentials: true,
  }) as ChatSocket);
}

export function mergeMessages(current: ChatMessage[], incoming: ChatMessage[]) {
  const map = new Map(current.map((m) => [m.id, m]));
  incoming.forEach((m) => map.set(m.id, m));
  return [...map.values()].sort((a, b) => a.seq - b.seq);
}

// The cursor covers only contiguous history. A late REST response must never
// move it backwards or skip a missing message after a reconnect.
export function conversationStream(
  id: string,
  fetchPage: (after?: number) => Promise<ChatMessage[]>,
  receive: (messages: ChatMessage[], firstPage: boolean) => void,
  markRead: (seq: number) => Promise<void>,
  visible: () => boolean,
  onError: (error: unknown) => void,
  onReady: () => void,
) {
  let cursor: number | undefined;
  let read = 0;
  let active = true;
  let busy = false;
  let pending = false;
  let retry: ReturnType<typeof setTimeout> | undefined;

  async function sync(history = true) {
    if (!active) return;
    if (busy) {
      pending = true;
      return;
    }
    busy = true;
    clearTimeout(retry);
    try {
      if (history) {
        let more = true;
        while (more) {
          const page = await fetchPage(cursor);
          if (!active) return;
          receive(page, cursor === undefined);
          cursor = Math.max(cursor ?? 0, page.at(-1)?.seq ?? 0);
          more = page.length === 50;
        }
      }
      if (cursor && cursor > read && visible()) {
        const target = cursor;
        await markRead(target);
        read = target;
      }
      if (active) onReady();
    } catch (error) {
      if (active) {
        retry = setTimeout(refresh, 3000);
        onError(error);
      }
    } finally {
      busy = false;
      if (active && pending) {
        pending = false;
        refresh();
      }
    }
  }
  function refresh() {
    void sync();
  }
  function message(item: ChatMessage) {
    if (!active || item.conversation_id !== id) return;
    receive([item], false);
    if (cursor === undefined || item.seq > cursor + 1) {
      refresh();
      return;
    }
    if (item.seq <= cursor) return;
    cursor = item.seq;
    void sync(false);
  }
  return {
    refresh,
    message,
    stop() {
      active = false;
      clearTimeout(retry);
    },
  };
}
