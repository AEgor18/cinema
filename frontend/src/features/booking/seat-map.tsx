import type { Seat } from "@/entities/cinema/model";
import { money } from "@/shared/lib/format";

export function SeatMap({
  seats,
  selected,
  locked,
  onToggle,
}: {
  seats: Seat[];
  selected: string[];
  locked: boolean;
  onToggle: (id: string) => void;
}) {
  const rows = new Map<number, Seat[]>();
  for (const seat of seats) {
    const row = rows.get(seat.row_number) ?? [];
    row.push(seat);
    rows.set(seat.row_number, row);
  }

  return (
    <div className="panel seat-panel">
      <h2>Выберите места</h2>
      <div className="screen">Экран</div>
      <div className="seat-scroll">
        {[...rows]
          .sort(([a], [b]) => a - b)
          .map(([row, items]) => (
            <div className="seat-row" key={row}>
              <span>{row}</span>
              {items
                .sort((a, b) => a.seat_number - b.seat_number)
                .map((seat) => {
                  const picked = selected.includes(seat.id);
                  return (
                    <button
                      className={`seat ${seat.seat_type === "vip" ? "vip" : ""}`}
                      type="button"
                      key={seat.id}
                      aria-label={`Ряд ${row}, место ${seat.seat_number}, ${money(seat.price_rub)}`}
                      aria-pressed={picked}
                      disabled={locked || (!seat.is_available && !picked)}
                      onClick={() => onToggle(seat.id)}
                    >
                      {seat.seat_number}
                    </button>
                  );
                })}
            </div>
          ))}
      </div>
      {rows.size === 0 && <p className="muted">Для сеанса пока нет мест.</p>}
      <div className="seat-key">
        <span>□ Стандарт</span>
        <span className="accent">◇ VIP</span>
        <span>■ Недоступно</span>
      </div>
    </div>
  );
}
