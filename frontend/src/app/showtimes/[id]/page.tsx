import { Suspense } from "react";
import { ShowtimePage } from "@/views/booking/showtime";

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <ShowtimePage id={id} />
    </Suspense>
  );
}
