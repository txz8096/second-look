import type { Metadata } from "next";
import { Footer } from "@/components/Footer";
import { Nav } from "@/components/Nav";
import { NotFoundPath } from "@/components/NotFoundPath";
import { Container, PrimaryButton, TextLink } from "@/components/ui";
import { links } from "@/lib/site";

export const metadata: Metadata = {
  title: "Page not found | Second Look",
};

export default function NotFound() {
  return (
    <>
      <Nav variant="not-found" />
      <main className="flex flex-1">
        <Container className="grid content-start gap-10 pt-14 pb-12 lg:grid-cols-[minmax(0,520px)_minmax(0,480px)] lg:content-center lg:items-center lg:justify-between lg:gap-20 lg:py-24">
          <div className="flex flex-col gap-4 lg:gap-5">
            <p className="font-code text-[13px] font-medium tracking-[1.5px] text-accent uppercase">
              Error 404
            </p>
            <h1 className="font-display text-section leading-[1.06] font-bold tracking-[-1.5px] lg:text-[52px] lg:leading-[1.04] lg:tracking-[-2px]">
              This page isn’t here
            </h1>
            <p className="pt-1 text-base leading-[1.55] text-text-2">
              The link may be out of date, or the address has a typo. Everything else in Second Look is where you left it.
            </p>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1 pt-2">
              <PrimaryButton href={links.home} className="font-semibold">Back to home</PrimaryButton>
              <TextLink href={links.sampleReport}>See sample report</TextLink>
            </div>
          </div>
          <section className="overflow-hidden rounded-[14px] border border-accent/28 bg-[#171717] shadow-[0_24px_48px_#00000073,0_4px_12px_#0000004d] text-[#fafafa]">
            <div className="flex items-center justify-between gap-3 border-b border-white/10 bg-accent/8 px-5 py-4 lg:px-6">
              <h2 className="font-display text-base leading-[1.4] font-bold text-accent">
                Second look at this link
              </h2>
              <span className="rounded-full border border-white/15 px-2 py-1 font-code text-xs leading-none font-medium text-[#ff8f85]">
                404
              </span>
            </div>
            <div className="flex flex-col gap-3 p-5 lg:p-6">
              <p className="font-display text-lg leading-[1.3] font-bold tracking-[-0.2px]">
                No page lives at this address
              </p>
              <NotFoundPath home={links.home} sampleReport={links.sampleReport} />
              <p className="text-[15px] leading-normal">
                Check the address for a typo, or start from the home page.
              </p>
            </div>
          </section>
        </Container>
      </main>
      <Footer variant="not-found" />
    </>
  );
}
