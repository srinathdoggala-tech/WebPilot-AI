import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'WebPilot AI — Autonomous Browser Research Command Center',
  description:
    'Read-only autonomous browser research control plane with strict domain allowlists, durable persistence, and fail-closed source provenance.',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#090d16] text-slate-100 selection:bg-cyan-500/30 selection:text-cyan-100">
        {children}
      </body>
    </html>
  );
}
