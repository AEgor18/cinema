import Link from "next/link";
export function Feedback({
  loading,
  error,
  retry,
}: {
  loading?: boolean;
  error?: string;
  retry?: () => void;
}) {
  if (loading)
    return (
      <p className="notice" role="status">
        Загрузка…
      </p>
    );
  if (!error) return null;
  return (
    <div className="notice error" role="alert">
      {error}
      {retry && (
        <button className="button secondary" onClick={retry}>
          Повторить
        </button>
      )}
    </div>
  );
}
export function LoginRequired({ next }: { next: string }) {
  return (
    <div className="notice">
      <p>Войдите в аккаунт, чтобы продолжить.</p>
      <Link
        className="button primary"
        href={`/login?next=${encodeURIComponent(next)}`}
      >
        Войти
      </Link>
    </div>
  );
}
