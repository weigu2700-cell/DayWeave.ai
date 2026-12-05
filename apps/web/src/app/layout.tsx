import { brand, siteOrigin } from "./_seo/site";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import "./monochrome-tones.css";
import "./planner-theme.css";
import "@dayweave/ui/glass.css";
import { Toaster } from "@/components/ui/sonner";
import { WorkspaceThemeProvider } from "@/providers/workspace-theme";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: { default: brand, template: `%s | ${brand}` },
  metadataBase: siteOrigin ? new URL(siteOrigin) : undefined,
  applicationName: brand,
  robots: { index: false, follow: false },
};

export const viewport = { colorScheme: "light dark" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN" suppressHydrationWarning className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col">
        <WorkspaceThemeProvider>{children}<Toaster position="top-right" /></WorkspaceThemeProvider>
      </body>
    </html>
  );
}
