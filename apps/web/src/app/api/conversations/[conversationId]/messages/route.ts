import { proxyBackend } from "@/lib/api/server/bff";

export async function GET(request: Request, { params }: { params: Promise<{ conversationId: string }> }) {
  const { conversationId } = await params;
  return proxyBackend(request, `/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`);
}
