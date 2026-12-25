export type Film = {
  id: string;
  title: string;
  description: string | null;
  duration_minutes: number;
  minimum_age: number;
};
export type Showtime = {
  id: string;
  film_id: string;
  hall_id: string;
  starts_at: string;
  booking_closes_at: string;
  status: string;
};
export type Seat = {
  id: string;
  row_number: number;
  seat_number: number;
  seat_type: string;
  price_rub: number;
  is_available: boolean;
};
export type Hold = { id: string; expires_at: string; seat_ids: string[] };
export type Order = { id: string; showtime_id: string; created_at: string };
export type Ticket = {
  id: string;
  row_number: number;
  seat_number: number;
  price_rub: number;
};
export type OrderDetail = {
  order_id: string;
  showtime_id: string;
  created_at: string;
  tickets: Ticket[];
};
export type User = {
  id: string;
  username: string;
  email: string;
  status: string;
  birth_date: string;
};
