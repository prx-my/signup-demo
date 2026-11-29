import { notFound } from "next/navigation";
import { Chat } from "@/components/chat";
import { Rail } from "@/components/rail";

// Reads the URL, so it renders per request.
export const instant = false;

/** One change request: /p/<project>/<title-slug>-<id>. Only the id matters, so a renamed chat's old links still work. */
export default async function ChatPage({ params }: PageProps<"/p/[slug]/[chat]">) {
  const { slug, chat } = await params;
  const id = /-?([0-9a-f]{8})$/.exec(chat)?.[1];
  if (!id) notFound();

  return (
    <div className="app twig-workspace">
      <Rail project={slug} chat={id} />
      <Chat key={id} chatId={id} project={slug} />
    </div>
  );
}
