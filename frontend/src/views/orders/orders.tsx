"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { Ticket as TicketIcon, ArrowUpRight } from "lucide-react";
import type {
  Film,
  Order,
  OrderDetail,
  Showtime,
  User,
} from "@/entities/cinema/model";
import { useSession } from "@/features/auth/session";
import { api } from "@/shared/api/client";
import { dateTime, errorText, money } from "@/shared/lib/format";
import { useResource } from "@/shared/api/use-resource";
import { Feedback, LoginRequired } from "@/shared/ui/feedback";

export function Orders() {
  const { request, ready, signedIn } = useSession();
  const [page, setPage] = useState(0);
  const load = useCallback(async () => {
    if (!signedIn) return [];
    const orders = await request<Order[]>(
      `/orders?limit=20&offset=${page * 20}`,
    );
    return Promise.all(
      orders.map(async (order) => {
        const show = await api<Showtime>(
          `/showtimes/${order.showtime_id}`,
        ).catch(() => null);
        const film = show
          ? await api<Film>(`/films/${show.film_id}`).catch(() => null)
          : null;
        return { order, show, film };
      }),
    );
  }, [request, signedIn, page]);
  const { data, error, loading, reload } = useResource(load);
  return (
    <section className="shell section">
      <h1>Мои билеты</h1>
      {!ready ? (
        <Feedback loading />
      ) : !signedIn ? (
        <LoginRequired next="/orders" />
      ) : (
        <>
          <Feedback loading={loading} error={error} retry={reload} />
          {!loading && !error && !data?.length && (
            <div className="empty">
              <TicketIcon />
              <h3>У вас пока нет билетов</h3>
              <Link className="button primary" href="/#films">
                Открыть афишу
              </Link>
            </div>
          )}
          {!loading && !error && (
            <div className="order-list">
              {data?.map(({ order, show, film }) => (
                <Link
                  className="panel order-row"
                  key={order.id}
                  href={`/orders/${order.id}`}
                >
                  <TicketIcon className="accent" />
                  <div>
                    <strong>
                      {film?.title ?? `Заказ ${order.id.slice(0, 8)}`}
                    </strong>
                    <p className="muted">
                      {dateTime(show?.starts_at ?? order.created_at)}
                    </p>
                  </div>
                  <ArrowUpRight size={18} />
                </Link>
              ))}
            </div>
          )}
          {(page > 0 || data?.length === 20) && (
            <div className="actions">
              <button
                className="button secondary"
                disabled={!page || loading}
                onClick={() => setPage(page - 1)}
              >
                Назад
              </button>
              <button
                className="button secondary"
                disabled={data?.length !== 20 || loading}
                onClick={() => setPage(page + 1)}
              >
                Далее
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

export function OrderPage({ id }: { id: string }) {
  const { request, ready, signedIn } = useSession();
  const confirmed = useSearchParams().get("confirmed") === "1";
  const load = useCallback(async () => {
    if (!signedIn) return null;
    const order = await request<OrderDetail>(`/orders/${id}`);
    const show = await api<Showtime>(`/showtimes/${order.showtime_id}`).catch(
      () => null,
    );
    const [film, hall] = show
      ? await Promise.all([
          api<Film>(`/films/${show.film_id}`).catch(() => null),
          api<{ name: string }>(`/halls/${show.hall_id}`).catch(() => null),
        ])
      : [null, null];
    return { order, show, film, hall };
  }, [id, request, signedIn]);
  const { data, error, loading, reload } = useResource(load);
  return (
    <section className="shell section narrow">
      <Link className="back" href="/orders">
        ← Мои билеты
      </Link>
      <h1>{confirmed ? "Заказ оформлен" : "Детали заказа"}</h1>
      {!ready ? (
        <Feedback loading />
      ) : !signedIn ? (
        <LoginRequired next={`/orders/${id}`} />
      ) : (
        <>
          <Feedback loading={loading} error={error} retry={reload} />
          {data && !error && (
            <>
              <p className="muted order-number">Заказ {data.order.order_id}</p>
              <h2>{data.film?.title ?? "Билеты"}</h2>
              {data.show && (
                <p className="muted">
                  {dateTime(data.show.starts_at)}
                  {data.hall ? ` · ${data.hall.name}` : ""}
                </p>
              )}
              <div className="order-list">
                {data.order.tickets.map((ticket) => (
                  <div className="panel order-row" key={ticket.id}>
                    <TicketIcon className="accent" />
                    <strong>
                      Ряд {ticket.row_number}, место {ticket.seat_number}
                    </strong>
                    <span>{money(ticket.price_rub)}</span>
                  </div>
                ))}
              </div>
              <div className="total">
                Итого{" "}
                <strong>
                  {money(
                    data.order.tickets.reduce(
                      (sum, ticket) => sum + ticket.price_rub,
                      0,
                    ),
                  )}
                </strong>
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}

export function Account() {
  const session = useSession();
  const { request, signedIn, ready } = session;
  const router = useRouter();
  const [actionError, setActionError] = useState("");
  const load = useCallback(
    () => (signedIn ? request<User>("/users/me") : Promise.resolve(null)),
    [request, signedIn],
  );
  const { data, error, loading, reload } = useResource(load);
  async function logout() {
    try {
      await session.logout();
      router.replace("/");
    } catch (reason) {
      setActionError(errorText(reason));
    }
  }
  return (
    <section className="shell section narrow">
      <h1>Профиль</h1>
      {!ready ? (
        <Feedback loading />
      ) : !signedIn ? (
        <LoginRequired next="/account" />
      ) : (
        <>
          <Feedback loading={loading} error={error} retry={reload} />
          {data && !error && (
            <div className="panel form-panel">
              <h2>{data.username}</h2>
              <p>{data.email}</p>
              <p className="muted">Дата рождения: {data.birth_date}</p>
              <div className="actions">
                <Link className="button primary" href="/orders">
                  Мои билеты
                </Link>
                <button className="button secondary" onClick={logout}>
                  Выйти
                </button>
              </div>
            </div>
          )}
        </>
      )}
      <Feedback error={actionError} />
    </section>
  );
}
