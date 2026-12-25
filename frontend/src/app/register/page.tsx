import { Suspense } from "react";
import { AuthForm } from "@/views/auth/auth";

export default function Page() {
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <AuthForm register />
    </Suspense>
  );
}
