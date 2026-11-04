import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Siber Güvenlik Tutor",
  description: "Ders kaynaklarına dayanan siber güvenlik öğretmen asistanı",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="tr" className="h-full antialiased">
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
