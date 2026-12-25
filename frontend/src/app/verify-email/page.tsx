import { Suspense } from "react";
import { VerifyEmail } from "@/views/auth/auth";

export default function Page() {
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <VerifyEmail />
    </Suspense>
  );
}
