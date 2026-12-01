import { links } from "@/lib/site";
import { Wordmark } from "./Wordmark";

const navLinks = [
  { label: "Sample report", href: links.sampleReport },
  { label: "FAQ", href: "#faq" },
];

export function Nav() {
  return (
    <header className="sticky top-0 z-50 border-b border-rule bg-paper">
      <nav className="mx-auto flex w-full max-w-[1440px] items-center justify-between gap-6 px-5 py-5 md:px-10 xl:px-[120px]">
        <div className="flex shrink-0 items-center gap-3">
          <a href="#top" className="inline-flex min-h-11 items-center">
            <Wordmark className="h-7 w-auto md:h-8" />
          </a>
          <span className="hidden h-5 items-center whitespace-nowrap rounded-full border border-rule px-2 text-xs leading-none font-medium text-ink sm:inline-flex">
            Early access
          </span>
        </div>
        <div className="flex items-center gap-8">
          <ul className="hidden items-center gap-8 lg:flex">
            {navLinks.map((link) => (
              <li key={link.label}>
                <a
                  href={link.href}
                  className="inline-flex min-h-11 items-center font-body text-[15px] whitespace-nowrap text-text-2 transition-colors hover:text-ink"
                >
                  {link.label}
                </a>
              </li>
            ))}
          </ul>
          <a
            href="#install"
            className="inline-flex min-h-11 items-center rounded-md bg-accent px-[18px] py-2.5 font-body text-[15px] leading-[1.25] font-medium whitespace-nowrap text-on-accent transition-[background-color,scale] duration-150 ease-out hover:bg-accent/90 motion-safe:active:scale-[0.97]"
          >
            Get the skill
          </a>
        </div>
      </nav>
    </header>
  );
}
