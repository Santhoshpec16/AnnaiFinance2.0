import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def get_ist_today() -> date:
    """Return the current calendar date in Asia/Kolkata (IST)."""
    return datetime.now(IST).date()


def to_ist(dt: datetime) -> datetime:
    """Convert a timezone-aware datetime to Asia/Kolkata (IST)."""
    return dt.astimezone(IST)


def parse_month_bounds(month: str) -> tuple[date, date, int, int, int]:
    """
    Parse YYYY-MM into (month_start, next_month_start, year, month_num, days_in_month).

    Raises ValueError for invalid format or out-of-range month.
    """
    raw = (month or "").strip()
    parts = raw.split("-")
    if len(parts) != 2 or not (len(parts[0]) == 4 and len(parts[1]) == 2):
        raise ValueError("Month must be in YYYY-MM format.")

    try:
        year = int(parts[0])
        month_num = int(parts[1])
    except ValueError as exc:
        raise ValueError("Month must be in YYYY-MM format.") from exc

    if year < 2000 or year > 2100:
        raise ValueError("Year must be between 2000 and 2100.")
    if month_num < 1 or month_num > 12:
        raise ValueError("Month must be between 01 and 12.")

    days_in_month = calendar.monthrange(year, month_num)[1]
    month_start = date(year, month_num, 1)
    if month_num == 12:
        next_month_start = date(year + 1, 1, 1)
    else:
        next_month_start = date(year, month_num + 1, 1)

    return month_start, next_month_start, year, month_num, days_in_month


def get_period_bounds(
    period: str,
    from_date: date | None = None,
    to_date: date | None = None,
    today: date | None = None,
) -> tuple[date, date]:
    """
    Resolve inclusive (start_date, end_date) for payment record periods.

    Weeks strictly follow Monday to Sunday.
    """
    ref_today = today or get_ist_today()
    normalized = (period or "").strip().upper()

    if normalized == "CURRENT_WEEK":
        start = ref_today - timedelta(days=ref_today.weekday())
        end = start + timedelta(days=6)
        return start, end

    if normalized == "PREVIOUS_WEEK":
        current_week_start = ref_today - timedelta(days=ref_today.weekday())
        start = current_week_start - timedelta(days=7)
        end = current_week_start - timedelta(days=1)
        return start, end

    if normalized == "CURRENT_MONTH":
        start = date(ref_today.year, ref_today.month, 1)
        days_in_month = calendar.monthrange(ref_today.year, ref_today.month)[1]
        end = date(ref_today.year, ref_today.month, days_in_month)
        return start, end

    if normalized == "PREVIOUS_MONTH":
        if ref_today.month == 1:
            year, month_num = ref_today.year - 1, 12
        else:
            year, month_num = ref_today.year, ref_today.month - 1
        start = date(year, month_num, 1)
        days_in_month = calendar.monthrange(year, month_num)[1]
        end = date(year, month_num, days_in_month)
        return start, end

    if normalized == "CUSTOM":
        if from_date is None or to_date is None:
            raise ValueError(
                "Both from_date and to_date are required for CUSTOM period."
            )
        if from_date > to_date:
            raise ValueError("from_date cannot be later than to_date.")
        return from_date, to_date

    raise ValueError(
        "Invalid period. Must be one of: CURRENT_WEEK, PREVIOUS_WEEK, "
        "CURRENT_MONTH, PREVIOUS_MONTH, CUSTOM."
    )
