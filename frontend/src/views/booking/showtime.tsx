'use client';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Armchair } from 'lucide-react';
import type {
	Film,
	Hold,
	Order,
	Seat,
	Showtime,
} from '@/entities/cinema/model';
import { useSession } from '@/features/auth/session';
import { SeatMap } from '@/features/booking/seat-map';
import { api } from '@/shared/api/client';
import { useResource } from '@/shared/api/use-resource';
import { dateTime, errorText, money } from '@/shared/lib/format';
import { Feedback } from '@/shared/ui/feedback';

export function ShowtimePage({ id }: { id: string }) {
	const router = useRouter();
	const { request, signedIn } = useSession();
	const [selected, select] = useState<string[]>([]);
	const [hold, setHold] = useState<Hold>();
	const [now, setNow] = useState(Date.now);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState('');
	const attempt = useRef<{ selection: string; key: string } | null>(null);
	const load = useCallback(async () => {
		const [show, seats] = await Promise.all([
			api<Showtime>(`/showtimes/${id}`),
			api<Seat[]>(`/showtimes/${id}/seats`),
		]);
		const [film, hall] = await Promise.all([
			api<Film>(`/films/${show.film_id}`),
			api<{ name: string }>(`/halls/${show.hall_id}`),
		]);
		return { show, seats, film, hall };
	}, [id]);
	const resource = useResource(load);
	const { data, reload } = resource;
	useEffect(() => {
		if (!hold) return;
		const timer = window.setInterval(() => setNow(Date.now()), 1000);
		return () => window.clearInterval(timer);
	}, [hold]);
	const seconds = hold
		? Math.max(0, Math.ceil((Date.parse(hold.expires_at) - now) / 1000))
		: 0;
	const picked =
		data?.seats.filter((seat) => selected.includes(seat.id)) ?? [];
	const total = picked.reduce((sum, seat) => sum + seat.price_rub, 0);
	const path = `/showtimes/${id}/holds`;

	async function reserve() {
		const selection = [...selected].sort().join(',');
		if (attempt.current?.selection !== selection)
			attempt.current = { selection, key: crypto.randomUUID() };
		const result = await request<Hold>(path, {
			method: 'POST',
			body: JSON.stringify(selected),
			headers: { 'Idempotency-Key': attempt.current.key },
		});
		setNow(Date.now());
		setHold(result);
	}
	async function run(action: 'reserve' | 'confirm' | 'cancel') {
		setBusy(true);
		setError('');
		try {
			if (action === 'reserve') await reserve();
			if (action === 'confirm' && hold) {
				const order = await request<Order>(
					`${path}/${hold.id}/confirm`,
					{
						method: 'POST',
					},
				);
				router.push(`/orders/${order.id}?confirmed=1`);
			}
			if (action === 'cancel' && hold) {
				if (seconds > 0)
					await request(`${path}/${hold.id}`, { method: 'DELETE' });
				setHold(undefined);
				select([]);
				attempt.current = null;
				reload();
			}
		} catch (reason) {
			setError(errorText(reason));
			if (action === 'reserve') reload();
		} finally {
			setBusy(false);
		}
	}

	return (
		<section className='shell section'>
			<Link className='back' href={data ? `/films/${data.film.id}` : '/'}>
				<ArrowLeft size={16} /> К сеансам
			</Link>
			<Feedback
				loading={resource.loading}
				error={resource.error}
				retry={reload}
			/>
			{data && !resource.error && (
				<>
					<h1>{data.film.title}</h1>
					<p className='muted'>
						{dateTime(data.show.starts_at)} · {data.hall.name}
					</p>
					<div className='booking-layout'>
						<SeatMap
							seats={data.seats}
							selected={selected}
							locked={!!hold || busy}
							onToggle={(seatId) => {
								select((items) =>
									items.includes(seatId)
										? items.filter(
												(item) => item !== seatId,
											)
										: [...items, seatId],
								);
								attempt.current = null;
							}}
						/>
						<aside className='panel booking-summary'>
							<Armchair className='accent' size={25} />
							<h2>Ваши места</h2>
							{picked.length ? (
								<ul>
									{picked.map((seat) => (
										<li key={seat.id}>
											Ряд {seat.row_number}, место{' '}
											{seat.seat_number}
											<span>{money(seat.price_rub)}</span>
										</li>
									))}
								</ul>
							) : (
								<p className='muted'>
									Выберите места на схеме.
								</p>
							)}
							<div className='total'>
								Итого <strong>{money(total)}</strong>
							</div>
							<Feedback error={error} />
							{hold ? (
								<>
									<p>
										{seconds
											? `Бронь: ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
											: 'Время брони истекло.'}
									</p>
									<button
										className='button primary'
										disabled={!seconds || busy}
										onClick={() => run('confirm')}
									>
										Оформить заказ <ArrowRight size={16} />
									</button>
									<button
										className='button secondary'
										disabled={busy}
										onClick={() => run('cancel')}
									>
										{seconds
											? 'Снять бронь'
											: 'Выбрать снова'}
									</button>
								</>
							) : signedIn ? (
								<button
									className='button primary'
									disabled={!selected.length || busy}
									onClick={() => run('reserve')}
								>
									Забронировать <ArrowRight size={16} />
								</button>
							) : (
								<Link
									className='button primary'
									href={`/login?next=${encodeURIComponent(`/showtimes/${id}`)}`}
								>
									Войти для брони
								</Link>
							)}
						</aside>
					</div>
				</>
			)}
		</section>
	);
}
