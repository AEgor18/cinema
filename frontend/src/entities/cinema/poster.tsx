"use client";
import { useState } from "react";
import { Clapperboard } from "lucide-react";
import type { Film } from "./model";
export function Poster({ film }: { film: Film }) {
  const [failed, setFailed] = useState(false);
  return (
    <div className="poster">
      {failed ? (
        <div className="poster-fallback">
          <Clapperboard size={38} />
          <span>{film.title}</span>
        </div>
      ) : (
        /* eslint-disable-next-line @next/next/no-img-element */
        <img
          src={`/backend/films/${film.id}/poster`}
          alt={film.title}
          loading="lazy"
          onError={() => setFailed(true)}
        />
      )}
    </div>
  );
}
