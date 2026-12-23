import type { Metadata } from "next";
import { AuthProvider } from "@/components/auth-provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "APEX PULSE | Gym Trial Booking & Attendance Prediction",
  description:
    "Full-stack gym trial booking, waitlist management, attendance tracking, reminder outbox, and AI/ML no-show prediction platform (BUILSTRY PS #18).",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased selection:bg-sky-500/30 selection:text-sky-100">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
