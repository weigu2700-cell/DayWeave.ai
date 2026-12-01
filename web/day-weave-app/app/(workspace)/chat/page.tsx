import { Suspense } from "react";
import { isChatDate } from "@/features/chat/types";
import { canUseChat } from "@/features/chat/server/openai-chat";
import ChatView from "@/features/chat/components/chat-view";

export const metadata = { title: "小谱" };

export default function ChatPage({ searchParams }: PageProps<"/chat">) {
  return (
    <Suspense
      fallback={
        <p className="dw-page" role="status">
          正在打开小谱…
        </p>
      }
    >
      <ChatContent searchParams={searchParams} />
    </Suspense>
  );
}

async function ChatContent({ searchParams }: { searchParams: PageProps<"/chat">["searchParams"] }) {
  const { date } = await searchParams;
  return (
    <ChatView
      key={isChatDate(date) ? date : "chat"}
      date={isChatDate(date) ? date : undefined}
      enabled={canUseChat()}
    />
  );
}
