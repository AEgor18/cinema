"""Store showtime seat prices in whole rubles."""

from alembic import op

revision = "b2d8145bac30"
down_revision = "d1ed5387b745"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_showtime_seats_whole_rubles",
        "showtime_seats",
        "price_minor >= 100 AND price_minor % 100 = 0",
    )
    op.drop_constraint("ck_showtime_seats_whole_rubles", "showtime_seats", type_="check")
    op.drop_constraint("ck_showtime_seats_price_nonnegative", "showtime_seats", type_="check")
    op.alter_column("showtime_seats", "price_minor", new_column_name="price_rub")
    op.execute("UPDATE showtime_seats SET price_rub = price_rub / 100")
    op.create_check_constraint(
        "ck_showtime_seats_price_positive", "showtime_seats", "price_rub >= 1"
    )


def downgrade() -> None:
    op.drop_constraint("ck_showtime_seats_price_positive", "showtime_seats", type_="check")
    op.execute("UPDATE showtime_seats SET price_rub = price_rub * 100")
    op.alter_column("showtime_seats", "price_rub", new_column_name="price_minor")
    op.create_check_constraint(
        "ck_showtime_seats_price_nonnegative", "showtime_seats", "price_minor >= 0"
    )
