import { Suspense } from "react";
import { ConversationPage } from "@/components/chat/conversation-page";

export const metadata = { title: "Chat · Marketplace" };

async function ConversationRoute({
  params,
}: {
  params: Promise<{ conversation_id: string }>;
}) {
  const { conversation_id } = await params;
  return (
    <ConversationPage key={conversation_id} conversationId={conversation_id} />
  );
}

export default function ChatPage({
  params,
}: {
  params: Promise<{ conversation_id: string }>;
}) {
  return (
    <Suspense fallback={<p role="status">Loading conversation…</p>}>
      <ConversationRoute params={params} />
    </Suspense>
  );
}
