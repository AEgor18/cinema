import { Suspense } from "react";
import { Home } from "@/views/catalog/home";

export default function Page() {
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <Home />
    </Suspense>
  );
}
