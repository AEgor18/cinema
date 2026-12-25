"use client";
import {
  ArrowDown,
  ArrowUpRight,
  CalendarDays,
  Clapperboard,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useState } from "react";
import { Poster } from "@/entities/cinema/poster";
import type { Film } from "@/entities/cinema/model";
import { api } from "@/shared/api/client";
import { useResource } from "@/shared/api/use-resource";
import { Feedback } from "@/shared/ui/feedback";

export function Home() {
  const [page, setPage] = useState(0);
  const load = useCallback(
    () => api<Film[]>(`/films?limit=12&offset=${page * 12}`),
    [page],
  );
  const { data, error, loading, reload } = useResource(load);
  return (
    <>
      <section className="hero">
        <div className="shell hero-inner">
          <div className="hero-content">
            <h1>
              Время
              <br />
              <em>
                для кино<span>.</span>
              </em>
            </h1>
            <p>
              Выберите фильм, найдите любимое место
              <br className="wide-break" /> и устройте себе вечер в кино.
            </p>
            <a className="button primary" href="#films">
              Смотреть афишу <ArrowDown size={17} />
            </a>
          </div>
          <span className="hero-mark" aria-hidden="true">
            <Clapperboard size={24} />
          </span>
        </div>
      </section>
      <section className="shell section" id="films">
        <div className="section-head">
          <h2>
            Сейчас в кино<span>.</span>
          </h2>
          <span className="section-tag">
            <CalendarDays size={16} /> Афиша
          </span>
        </div>
        <Feedback loading={loading} error={error} retry={reload} />
        {!loading && !error && data?.length === 0 && (
          <div className="empty">
            <Clapperboard size={29} />
            <h3>Пока нет фильмов в афише</h3>
            <p>Загляните позже, чтобы выбрать сеанс.</p>
          </div>
        )}
        {!loading && !error && (
          <div className="film-grid">
            {data?.map((film) => (
              <Link
                className="film-card"
                key={film.id}
                href={`/films/${film.id}`}
              >
                <div className="poster-wrap">
                  <Poster film={film} />
                  <span className="age">{film.minimum_age}+</span>
                </div>
                <div className="film-caption">
                  <div>
                    <h3>{film.title}</h3>
                    <p>{film.duration_minutes} мин</p>
                  </div>
                  <ArrowUpRight size={19} />
                </div>
              </Link>
            ))}
          </div>
        )}
        {(page > 0 || data?.length === 12) && (
          <div className="actions">
            <button
              className="button secondary"
              disabled={loading || !page}
              onClick={() => setPage(page - 1)}
            >
              Назад
            </button>
            <button
              className="button secondary"
              disabled={loading || data?.length !== 12}
              onClick={() => setPage(page + 1)}
            >
              Далее
            </button>
          </div>
        )}
      </section>
    </>
  );
}
