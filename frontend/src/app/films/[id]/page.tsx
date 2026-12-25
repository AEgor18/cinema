import { Suspense } from "react";
import { FilmPage } from "@/views/catalog/film";

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <Suspense fallback={<p className="shell notice">Загрузка…</p>}>
      <FilmPage id={id} />
    </Suspense>
  );
}
