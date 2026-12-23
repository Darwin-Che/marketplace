export class ConversationRequestError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ConversationRequestError";
    this.status = status;
  }
}

export type Conversation = {
  id: string;
  seller_id: string;
  created: boolean;
};

export async function startConversation(
  listingId: string,
): Promise<Conversation> {
  const response = await fetch("/api/conversations", {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ listing_id: listingId }),
  });
  if (!response.ok) {
    let message = "Could not start a conversation. Please try again.";
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      // Proxies may return a non-JSON error response.
    }
    throw new ConversationRequestError(message, response.status);
  }
  return (await response.json()) as Conversation;
}

export type ChatMessage = {
  conversation_id: string;
  client_idem_id: string;
  id: string;
  sender_id: string;
  seq: number;
  body: string;
  sent_at: string;
};

async function messageRequest(path: string, init?: RequestInit) {
  const response = await fetch(`/api/conversations${path ? `/${path}` : ""}`, {
    credentials: "same-origin",
    cache: "no-store",
    ...init,
  });
  if (!response.ok) {
    let message = "Could not load or send messages. Please try again.";
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      /* Keep the fallback for proxy errors. */
    }
    throw new ConversationRequestError(message, response.status);
  }
  return response.status === 204 ? undefined : response.json();
}

export type MessageQuery = {
  limit?: number;
  before_seq?: number;
  after_seq?: number;
};

export function fetchMessages(
  id: string,
  options: MessageQuery = {},
): Promise<ChatMessage[]> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(options)) {
    if (value !== undefined) query.set(key, String(value));
  }
  return messageRequest(`${encodeURIComponent(id)}/messages?${query}`);
}

export function sendMessage(
  id: string,
  body: string,
  clientId: string,
): Promise<ChatMessage> {
  return messageRequest(`${encodeURIComponent(id)}/send`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body, client_idem_id: clientId }),
  });
}

export type ConversationSummary = {
  listing: {
    id: string;
    title: string;
    cover_image: string;
    price: number;
  } | null;
  id: string;
  other_user: {
    id: string;
    username: string;
    name: string;
    avatar_url: string | null;
    edu_verified: boolean;
    created_at: string;
    rating_average: number | null;
    rating_count: number;
  };
  created_at: string;
  last_activity_at: string;
  latest_message: ChatMessage | null;
  read_mark_seq: number;
  has_unread: boolean;
};

export function fetchConversations(): Promise<ConversationSummary[]> {
  return messageRequest("");
}

const notifiedReadMarks = new Map<string, number>();

export async function markConversationRead(
  id: string,
  seq: number,
): Promise<void> {
  await messageRequest(`${encodeURIComponent(id)}/read`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ seq }),
  });
  if (
    typeof window !== "undefined" &&
    seq > (notifiedReadMarks.get(id) ?? -1)
  ) {
    notifiedReadMarks.set(id, seq);
    window.dispatchEvent(new Event("marketplace:chat-read"));
  }
}
