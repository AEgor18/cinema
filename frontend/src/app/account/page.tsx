import { Suspense } from "react";
import { Account } from "@/views/orders/orders";

export default function Page() {
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <Account />
    </Suspense>
  );
}
