import { Suspense } from "react";
import { Orders } from "@/views/orders/orders";

export default function Page() {
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <Orders />
    </Suspense>
  );
}
