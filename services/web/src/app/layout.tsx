import type { Metadata } from "next";
import { DM_Sans, Geist_Mono } from "next/font/google";
import { SiteHeader } from "@/components/navigation/site-header";
import { MobileNavigation } from "@/components/navigation/site-navigation";
import { UnreadChatsProvider } from "@/components/chat/unread-provider";
import "./globals.css";

const dmSans = DM_Sans({
  variable: "--font-dm-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Marketplace",
  description: "Discover useful things from people nearby.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${dmSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <UnreadChatsProvider>
          <SiteHeader />
          <main
            id="main-content"
            tabIndex={-1}
            className="mx-auto w-full max-w-[1200px] flex-1 px-4 pb-[calc(7rem+env(safe-area-inset-bottom))] pt-8 sm:px-7 sm:pt-10 lg:px-10 lg:pb-16"
          >
            {children}
          </main>
          <MobileNavigation />
        </UnreadChatsProvider>
      </body>
    </html>
  );
}
