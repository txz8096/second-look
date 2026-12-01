import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Manrope } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

const manrope = Manrope({
  subsets: ["latin"],
  variable: "--font-manrope",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
});

const title = "Second Look";
const description =
  "Second Look reviews your AI sessions across your apps, finds recurring patterns, and makes recommendations to try.";

// Link previews in Slack, iMessage and LinkedIn read these. Crawlers need an absolute
// image URL, so the share image points at the production site.
const siteUrl = "https://txz8096.github.io/second-look";
const shareImage = {
  url: `${siteUrl}/og.png`,
  width: 1200,
  height: 630,
  alt: "Second Look: find what slows down your AI workflow",
};

export const metadata: Metadata = {
  title,
  description,
  openGraph: { title, description, siteName: title, type: "website", url: siteUrl, images: [shareImage] },
  twitter: { card: "summary_large_image", title, description, images: [shareImage.url] },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${manrope.variable} ${jetbrainsMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
