'use client';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { useState, type FormEvent } from 'react';
import { ArrowRight, MailCheck } from 'lucide-react';
import { useSession } from '@/features/auth/session';
import { api } from '@/shared/api/client';
import { errorText } from '@/shared/lib/format';
import { Feedback } from '@/shared/ui/feedback';

export function AuthForm({ register }: { register?: boolean }) {
	const router = useRouter();
	const params = useSearchParams();
	const session = useSession();
	const [sent, setSent] = useState('');
	const [error, setError] = useState('');
	const [busy, setBusy] = useState(false);
	const next = params.get('next');
	async function submit(event: FormEvent<HTMLFormElement>) {
		event.preventDefault();
		const values = Object.fromEntries(new FormData(event.currentTarget));
		setBusy(true);
		setError('');
		try {
			if (register) {
				await api('/users', {
					method: 'POST',
					body: JSON.stringify(values),
				});
				setSent(String(values.email));
			} else {
				await session.login(
					String(values.identifier).trim(),
					String(values.password),
				);
				router.replace(
					next?.startsWith('/') &&
						!next.startsWith('//') &&
						!next.includes('\\')
						? next
						: '/',
				);
			}
		} catch (reason) {
			setError(errorText(reason));
		} finally {
			setBusy(false);
		}
	}
	return (
		<section className='shell section narrow'>
			<div className='panel form-panel'>
				{sent ? (
					<>
						<MailCheck className='accent' size={32} />
						<h1>Проверьте почту</h1>
						<p>
							Мы отправим ссылку для подтверждения на{' '}
							<strong>{sent}</strong>.
						</p>
						<Link className='button secondary' href='/login'>
							Перейти ко входу
						</Link>
					</>
				) : (
					<>
						<h1>{register ? 'Регистрация' : 'Вход'}</h1>
						<form onSubmit={submit}>
							{register ? (
								<>
									<label>
										Имя пользователя
										<input
											name='username'
											autoComplete='username'
											required
											minLength={3}
											maxLength={35}
										/>
									</label>
									<label>
										Электронная почта
										<input
											name='email'
											type='email'
											autoComplete='email'
											required
										/>
									</label>
									<label>
										Дата рождения
										<input
											name='birth_date'
											type='date'
											required
										/>
									</label>
								</>
							) : (
								<label>
									Почта или имя пользователя
									<input
										name='identifier'
										autoComplete='username'
										required
									/>
								</label>
							)}
							<label>
								Пароль
								<input
									name='password'
									type='password'
									autoComplete={
										register
											? 'new-password'
											: 'current-password'
									}
									required
									minLength={8}
									maxLength={128}
								/>
							</label>
							<Feedback error={error} />
							<button className='button primary' disabled={busy}>
								{busy
									? 'Подождите…'
									: register
										? 'Создать аккаунт'
										: 'Войти'}{' '}
								<ArrowRight size={17} />
							</button>
						</form>
						<p className='muted'>
							{register ? 'Есть аккаунт? ' : 'Впервые здесь? '}
							<Link
								className='text-link'
								href={register ? '/login' : '/register'}
							>
								{register ? 'Войти' : 'Зарегистрироваться'}
							</Link>
						</p>
					</>
				)}
			</div>
		</section>
	);
}

export function VerifyEmail() {
	const token = useSearchParams().get('token');
	const [done, setDone] = useState(false);
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState('');
	async function verify() {
		setBusy(true);
		setError('');
		try {
			await api('/users/verify-email', {
				method: 'POST',
				body: JSON.stringify({ token }),
			});
			setDone(true);
			window.history.replaceState(null, '', '/verify-email');
		} catch (reason) {
			setError(errorText(reason));
		} finally {
			setBusy(false);
		}
	}
	return (
		<section className='shell section narrow'>
			<div className='panel form-panel'>
				<MailCheck className='accent' size={32} />
				<h1>{done ? 'Почта подтверждена' : 'Подтверждение почты'}</h1>
				<Feedback
					error={
						error ||
						(!done && !token
							? 'В ссылке отсутствует токен подтверждения.'
							: '')
					}
				/>
				{done ? (
					<Link className='button primary' href='/login'>
						Войти в аккаунт
					</Link>
				) : (
					<button
						className='button primary'
						onClick={verify}
						disabled={!token || busy}
					>
						{busy ? 'Подтверждаем…' : 'Подтвердить почту'}
					</button>
				)}
			</div>
		</section>
	);
}
