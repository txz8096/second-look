import { links } from "@/lib/site";
import { CopyButton } from "./CopyButton";
import { Container, SectionHeading } from "./ui";

const INSTALL_PROMPT = `Help me install Second Look using ${links.github}#for-ai-assistants. Then tell me how to start my first review.`;

function CodeBlock({ text }: { text: string }) {
  return (
    <div className="flex items-start gap-4 rounded-md border border-rule bg-dark p-5">
      <code className="min-w-0 flex-1 font-code text-sm leading-[1.55] break-words text-ink">{text}</code>
      <CopyButton text={text} label="Copy the install prompt" />
    </div>
  );
}

export function Install() {
  return (
    <section id="install" className="bg-dark">
      <Container className="grid gap-10 py-16 lg:grid-cols-[minmax(0,440px)_minmax(0,1fr)] lg:gap-20 xl:grid-cols-[480px_minmax(0,1fr)] xl:gap-16 xl:py-26">
        <div className="flex flex-col items-start gap-4" data-reveal>
          <SectionHeading>Install Second Look</SectionHeading>
          <p className="font-body text-base leading-[1.55] text-text-2">
            Paste this into your AI apps like Codex, Claude Code...
          </p>
        </div>
        <div className="min-w-0" data-reveal>
          <CodeBlock text={INSTALL_PROMPT} />
          <p className="mt-4 font-body text-base leading-[1.55] text-text-2">
            Runs on macOS or Linux with Python 3. On Windows, use it in claude.ai to review your claude.ai chats. Claude Code and Codex cloud sessions aren&rsquo;t included.
          </p>
        </div>
      </Container>
    </section>
  );
}
