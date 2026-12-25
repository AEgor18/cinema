import type { Metadata } from "next";
import type { ReactNode } from "react";
import { SessionProvider } from "@/features/auth/session";
import { Header } from "@/widgets/header/header";
import "./styles.css";

export const metadata: Metadata = {
  title: "Кадр — кинотеатр",
  description: "Афиша кинотеатра Кадр и бронирование билетов",
};
export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru">
      <body>
        <SessionProvider>
          <Header />
          <main>{children}</main>
          <footer className="shell footer">
            <strong>КАДР.</strong>
            <span>Кинотеатр</span>
          </footer>
        </SessionProvider>
      </body>
    </html>
  );
}
