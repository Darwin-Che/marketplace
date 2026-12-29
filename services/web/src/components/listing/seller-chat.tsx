"use client";
import { Dialog as Primitive } from "@base-ui/react/dialog";
import Image from "next/image";
import { Store, Send, X, Package } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  Dialog,
  DialogPortal,
  DialogOverlay,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  fetchMessages,
  markConversationRead,
  sendMessage,
  ConversationRequestError,
  type ChatMessage,
} from "@/lib/conversations-client";
import { goToSignIn } from "@/lib/auth/use-current-user";

import {
  chatSocket,
  conversationStream,
  mergeMessages as merge,
} from "@/lib/chat-socket";

type Props = {
  conversationId: string;
  userId: string;
  sellerName: string;
  listingTitle?: string;
  listingImage?: string;
  listingPrice?: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};
export function ChatBody(props: Omit<Props, "open" | "onOpenChange">) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [hasOlder, setHasOlder] = useState(false);
  const [olderBusy, setOlderBusy] = useState(false);
  const scrollArea = useRef<HTMLDivElement>(null);
  const lastSeq = useRef(0);
  const [loadError, setLoadError] = useState("");
  const [error, setError] = useState("");
  const retry = useRef<{ body: string; id: string } | null>(null);
  const lock = useRef(false);
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const id = props.conversationId;
    const socket = chatSocket();
    const stream = conversationStream(
      id,
      (after_seq) => fetchMessages(id, { limit: 50, after_seq }),
      (batch, first) => {
        if (first) setHasOlder(batch.length === 50);
        setMessages((current) => merge(current, batch));
      },
      (seq) => markConversationRead(id, seq),
      () => document.visibilityState === "visible",
      (e) => {
        setLoading(false);
        if (
          e instanceof ConversationRequestError &&
          [401, 403].includes(e.status)
        ) {
          stream.stop();
          goToSignIn();
          return;
        }
        setLoadError("Messages couldn’t refresh. Reconnecting…");
      },
      () => {
        setLoading(false);
        setLoadError("");
      },
    );
    function resume() {
      if (document.visibilityState === "visible") stream.refresh();
    }
    socket.on("message.created", stream.message);
    socket.on("connect", stream.refresh);
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("focus", resume);
    const fallback = setInterval(() => {
      if (!socket.connected) resume();
    }, 5000);
    stream.refresh();
    return () => {
      stream.stop();
      clearInterval(fallback);
      socket.off("message.created", stream.message);
      socket.off("connect", stream.refresh);
      document.removeEventListener("visibilitychange", resume);
      window.removeEventListener("focus", resume);
    };
  }, [props.conversationId]);
  const newestSeq = messages.at(-1)?.seq ?? 0;
  useEffect(() => {
    if (newestSeq > lastSeq.current)
      bottom.current?.scrollIntoView({ block: "nearest" });
    lastSeq.current = newestSeq;
  }, [newestSeq]);

  async function loadOlder() {
    if (olderBusy || !messages.length) return;
    setOlderBusy(true);
    const area = scrollArea.current;
    const height = area?.scrollHeight ?? 0;
    const top = area?.scrollTop ?? 0;
    try {
      const page = await fetchMessages(props.conversationId, {
        limit: 50,
        before_seq: messages[0].seq,
      });
      setMessages((current) => merge(current, page));
      setHasOlder(page.length === 50);
      setLoadError("");
      requestAnimationFrame(() => {
        if (area) area.scrollTop = top + area.scrollHeight - height;
      });
    } catch {
      setLoadError("Couldn’t load earlier messages. Please try again.");
    } finally {
      setOlderBusy(false);
    }
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = draft.trim();
    if (!body || lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    if (retry.current?.body !== body)
      retry.current = { body, id: crypto.randomUUID() };
    try {
      const message = await sendMessage(
        props.conversationId,
        body,
        retry.current.id,
      );
      setMessages((current) => merge(current, [message]));
      setDraft("");
      retry.current = null;
    } catch (e) {
      if (e instanceof ConversationRequestError && e.status === 401)
        goToSignIn();
      else
        setError(
          e instanceof ConversationRequestError
            ? e.message
            : "Message not sent. Please try again.",
        );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <>
      <div
        ref={scrollArea}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain bg-muted/20 px-5 py-6"
      >
        <div className="mb-6 flex items-start gap-3">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
            <Store size={17} />
          </span>
          <div className="min-w-0 flex-1">
            <p className="mb-2 text-xs font-medium text-muted-foreground">
              Marketplace
            </p>
            <p className="rounded-2xl rounded-tl-sm border border-border bg-background px-4 py-3 text-sm leading-relaxed">
              Chat with {props.sellerName}
              {props.listingTitle ? " about this item." : "."}
            </p>
            {props.listingTitle && (
              <div className="mt-3 flex gap-3 rounded-xl border border-border bg-background p-3">
                {props.listingImage ? (
                  <Image
                    width={80}
                    height={80}
                    unoptimized
                    src={props.listingImage}
                    alt={props.listingTitle}
                    className="size-20 shrink-0 rounded-lg object-cover"
                  />
                ) : (
                  <div className="flex size-20 shrink-0 items-center justify-center rounded-lg bg-muted">
                    <Package />
                  </div>
                )}
                <div className="min-w-0 py-1">
                  <p className="line-clamp-2 text-sm font-medium">
                    {props.listingTitle}
                  </p>
                  <p className="mt-2 font-semibold text-primary">
                    {props.listingPrice === 0
                      ? "Free"
                      : new Intl.NumberFormat("en-US", {
                          style: "currency",
                          currency: "USD",
                          maximumFractionDigits: 2,
                        }).format(props.listingPrice ?? 0)}
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
        {loading && (
          <p
            role="status"
            className="text-center text-xs text-muted-foreground"
          >
            Loading conversation…
          </p>
        )}
        {!loading && !messages.length && !loadError && (
          <p className="py-8 text-center text-sm text-muted-foreground">
            Ask about availability, condition, or pickup.
          </p>
        )}
        {hasOlder && (
          <button
            type="button"
            disabled={olderBusy}
            onClick={loadOlder}
            className="mb-4 min-h-11 w-full rounded-lg border border-border text-sm font-medium text-primary disabled:opacity-50"
          >
            {olderBusy ? "Loading…" : "Load earlier messages"}
          </button>
        )}
        <div
          role="log"
          aria-label="Conversation messages"
          aria-live="polite"
          className="space-y-4"
        >
          {messages.map((m) => (
            <div
              key={m.id}
              className={`flex ${m.sender_id === props.userId ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 ${m.sender_id === props.userId ? "rounded-br-sm bg-primary text-primary-foreground" : "rounded-bl-sm border border-border bg-background"}`}
              >
                <p className="whitespace-pre-wrap text-sm [overflow-wrap:anywhere]">
                  {m.body}
                </p>
                <p className="mt-1 text-right text-[10px] opacity-65">
                  {new Date(m.sent_at).toLocaleString([], {
                    month: "short",
                    day: "numeric",
                    hour: "numeric",
                    minute: "2-digit",
                  })}
                </p>
              </div>
            </div>
          ))}
        </div>
        <div ref={bottom} />
      </div>
      <form
        onSubmit={submit}
        className="shrink-0 border-t border-border bg-background p-4 pb-[max(1rem,env(safe-area-inset-bottom))]"
      >
        {loadError && (
          <p role="status" className="mb-2 text-xs text-muted-foreground">
            {loadError}
          </p>
        )}
        {error && (
          <p role="alert" className="mb-2 text-sm text-destructive">
            {error}
          </p>
        )}
        <div className="flex items-end gap-2 rounded-2xl border border-input bg-muted/20 p-2 focus-within:ring-2 focus-within:ring-ring/40">
          <textarea
            aria-label="Message"
            placeholder="Type a message…"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            readOnly={busy}
            maxLength={4000}
            rows={2}
            className="max-h-32 min-h-12 min-w-0 flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none"
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <button
            type="submit"
            aria-label="Send message"
            disabled={busy || !draft.trim()}
            className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-40"
          >
            <Send size={18} />
          </button>
        </div>
        <p className="mt-2 text-center text-[11px] text-muted-foreground">
          {busy ? "Sending…" : "Enter to send · Shift + Enter for a new line"}
        </p>
      </form>
    </>
  );
}
export function SellerChat(props: Props) {
  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <DialogPortal>
        <DialogOverlay className="bg-black/15 backdrop-blur-none" />
        <Primitive.Popup className="fixed inset-y-0 right-0 z-50 flex h-dvh w-full flex-col border-l border-border bg-background shadow-2xl outline-none sm:max-w-[440px] motion-safe:transition-transform motion-safe:duration-200 data-starting-style:translate-x-full data-ending-style:translate-x-full">
          <header className="flex shrink-0 items-center gap-3 border-b border-border px-5 py-5">
            <span className="flex size-11 items-center justify-center rounded-full bg-primary text-primary-foreground">
              <Store size={23} />
            </span>
            <div className="min-w-0 flex-1">
              <DialogTitle className="font-semibold">
                Marketplace Chat
              </DialogTitle>
              <DialogDescription className="mt-1 truncate">
                {props.sellerName}
              </DialogDescription>
            </div>
            <Primitive.Close
              aria-label="Close chat"
              className="flex size-10 items-center justify-center rounded-full text-muted-foreground hover:bg-muted"
            >
              <X size={20} />
            </Primitive.Close>
          </header>
          <ChatBody key={props.conversationId} {...props} />
        </Primitive.Popup>
      </DialogPortal>
    </Dialog>
  );
}
