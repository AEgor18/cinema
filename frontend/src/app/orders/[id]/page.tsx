import { Suspense } from "react";
import { OrderPage } from "@/views/orders/orders";

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <OrderPage id={id} />
    </Suspense>
  );
}
