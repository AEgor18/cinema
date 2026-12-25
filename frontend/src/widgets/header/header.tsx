"use client";
import Link from "next/link";
import { Aperture, ArrowUpRight, UserRound } from "lucide-react";
import { usePathname } from "next/navigation";
import { useSession } from "@/features/auth/session";

export function Header() {
  const { signedIn } = useSession();
  const path = usePathname();
  return (
    <header className="site-header">
      <div className="shell header-inner">
        <Link href="/" className="brand">
          <Aperture size={25} strokeWidth={1.7} /> КАДР<span>.</span>
        </Link>
        <nav aria-label="Основная навигация">
          <Link
            className={
              path === "/" || path.startsWith("/films") ? "active" : ""
            }
            href="/#films"
          >
            Афиша
          </Link>
          <Link
            className={path.startsWith("/orders") ? "active" : ""}
            href="/orders"
          >
            Мои билеты
          </Link>
        </nav>
        <Link className="account-link" href={signedIn ? "/account" : "/login"}>
          <UserRound size={17} />
          <span>{signedIn ? "Профиль" : "Войти"}</span>
          <ArrowUpRight size={15} />
        </Link>
      </div>
    </header>
  );
}
