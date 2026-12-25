"use client";
import Link from "next/link";
import { useCallback } from "react";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import type { Film, Showtime } from "@/entities/cinema/model";
import { Poster } from "@/entities/cinema/poster";
import { api } from "@/shared/api/client";
import { useResource } from "@/shared/api/use-resource";
import { dateTime } from "@/shared/lib/format";
import { Feedback } from "@/shared/ui/feedback";

export function FilmPage({ id }: { id: string }) {
  const load = useCallback(async () => {
    const start = encodeURIComponent(new Date().toISOString());
    const [film, showtimes] = await Promise.all([
      api<Film>(`/films/${id}`),
      api<Showtime[]>(`/films/${id}/showtimes?start_time=${start}`),
    ]);
    return { film, showtimes };
  }, [id]);
  const { data, error, loading, reload } = useResource(load);
  const available = data?.showtimes.filter(
    (item) =>
      item.status !== "cancelled" &&
      Date.parse(item.booking_closes_at) > Date.now(),
  );
  return (
    <section className="shell section">
      <Link className="back" href="/#films">
        <ArrowLeft size={16} /> Афиша
      </Link>
      <Feedback loading={loading} error={error} retry={reload} />
      {data && !error && (
        <div className="film-detail">
          <Poster film={data.film} />
          <div>
            <div className="metadata">
              {data.film.minimum_age}+ · {data.film.duration_minutes} мин
            </div>
            <h1>{data.film.title}</h1>
            <p className="description">{data.film.description}</p>
            <h2>Сеансы</h2>
            <div className="schedule">
              {available?.map((item) => (
                <Link
                  className="button secondary"
                  key={item.id}
                  href={`/showtimes/${item.id}`}
                >
                  {dateTime(item.starts_at)} <ArrowUpRight size={16} />
                </Link>
              ))}
            </div>
            {available?.length === 0 && (
              <p className="muted">На этот фильм пока нет доступных сеансов.</p>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
