import calendar
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.timezone import get_ist_today, parse_month_bounds
from app.models.account import Account
from app.models.customer import Customer
from app.models.loan_cycle import LoanCycle
from app.services.report_service import (
    _matches_account_search,
    get_daily_collection_report,
    get_monthly_attendance_report,
)


XLSX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)
ZERO_MONEY = Decimal("0.00")

CURRENCY_FMT = "₹#,##0.00"
DATE_FMT = "DD-MMM-YYYY"
PCT_FMT = "0%"

TITLE_FONT = Font(bold=True, size=14, color="0F172A")
SUBTITLE_FONT = Font(italic=True, size=10, color="475569")
HEADER_FONT = Font(bold=True, size=10, color="FFFFFF")
TOTAL_FONT = Font(bold=True, size=10, color="0F172A")

HEADER_FILL = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
TOTAL_FILL = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
LEAVE_FILL = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

THIN_BORDER = Border(
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)
TOTAL_BORDER = Border(
    top=Side(style="medium", color="0F172A"),
    bottom=Side(style="double", color="0F172A"),
)


def _money(value) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def _month_label(year: int, month_num: int) -> tuple[str, str]:
    month_name = calendar.month_name[month_num]
    return f"{month_name} {year}", f"{month_name}_{year}"


def _workbook_to_bytes(wb: Workbook) -> bytes:
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


def _write_title_and_header(ws, title: str, subtitle: str, headers: list[str]):
    ws.cell(row=1, column=1, value=title).font = TITLE_FONT
    ws.cell(row=2, column=1, value=subtitle).font = SUBTITLE_FONT
    ws.row_dimensions[1].height = 24
    ws.row_dimensions[2].height = 18
    ws.row_dimensions[3].height = 8

    header_row = 4
    ws.row_dimensions[header_row].height = 22
    for col_idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=text)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", horizontal="left")
    return header_row


def _style_total_row(ws, row_idx: int, col_count: int):
    ws.row_dimensions[row_idx].height = 21
    for col_idx in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=col_idx)
        cell.font = TOTAL_FONT
        cell.fill = TOTAL_FILL
        cell.border = TOTAL_BORDER
        cell.alignment = Alignment(vertical="center", horizontal=cell.alignment.horizontal or "left")


# --------------------------------------------------
# Export 1 — Daily Collection Excel
# --------------------------------------------------


def build_daily_collection_excel(
    db: Session,
    collection_date: date | None = None,
) -> tuple[bytes, str]:
    report = get_daily_collection_report(db=db, collection_date=collection_date)
    target_date: date = report["collection_date"]
    items = report["items"]

    # Fetch mobile numbers in one bulk query without altering JSON report contract
    customer_ids = list({item["customer_id"] for item in items})
    mobile_by_customer: dict = {}
    if customer_ids:
        rows = db.execute(
            select(Customer.id, Customer.mobile_number).where(
                Customer.id.in_(customer_ids)
            )
        ).all()
        mobile_by_customer = {cid: mobile for cid, mobile in rows}

    wb = Workbook()
    ws = wb.active
    ws.title = "Daily Collection"

    headers = ["Customer", "Mobile", "Collection Time", "Cash", "GPay", "Total"]
    header_row = _write_title_and_header(
        ws,
        title="Annai Finance — Daily Collection Report",
        subtitle=f"Collection Date: {target_date.strftime('%d-%b-%Y')}",
        headers=headers,
    )

    for col_idx in (4, 5, 6):
        ws.cell(row=header_row, column=col_idx).alignment = Alignment(
            vertical="center", horizontal="right"
        )

    total_cash = ZERO_MONEY
    total_gpay = ZERO_MONEY
    grand_total = ZERO_MONEY

    row_idx = header_row + 1
    for item in items:
        cash = _money(item["cash_amount"])
        gpay = _money(item["gpay_amount"])
        total = _money(item["total_amount"])
        total_cash += cash
        total_gpay += gpay
        grand_total += total

        time_str = item["recorded_at"].strftime("%I:%M %p")
        ws.cell(row=row_idx, column=1, value=item["customer_name"])
        ws.cell(
            row=row_idx,
            column=2,
            value=mobile_by_customer.get(item["customer_id"]) or "",
        )
        ws.cell(row=row_idx, column=3, value=time_str)

        c_cash = ws.cell(row=row_idx, column=4, value=float(cash))
        c_gpay = ws.cell(row=row_idx, column=5, value=float(gpay))
        c_total = ws.cell(row=row_idx, column=6, value=float(total))
        for cell in (c_cash, c_gpay, c_total):
            cell.number_format = CURRENCY_FMT
            cell.alignment = Alignment(horizontal="right", vertical="center")
        row_idx += 1

    if row_idx > header_row + 1:
        ws.auto_filter.ref = f"A{header_row}:F{row_idx - 1}"
    else:
        ws.auto_filter.ref = f"A{header_row}:F{header_row}"

    ws.cell(row=row_idx, column=1, value="TOTAL")
    for col_idx, val in ((4, total_cash), (5, total_gpay), (6, grand_total)):
        cell = ws.cell(row=row_idx, column=col_idx, value=float(_money(val)))
        cell.number_format = CURRENCY_FMT
        cell.alignment = Alignment(horizontal="right", vertical="center")
    _style_total_row(ws, row_idx, len(headers))

    ws.freeze_panes = f"A{header_row + 1}"
    widths = [28, 16, 16, 16, 16, 18]
    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    filename = f"Annai_Daily_Collection_{target_date.isoformat()}.xlsx"
    return _workbook_to_bytes(wb), filename


# --------------------------------------------------
# Export 2 — Monthly Attendance Excel
# --------------------------------------------------


def build_monthly_attendance_excel(
    db: Session,
    month: str | None = None,
    search: str | None = None,
) -> tuple[bytes, str]:
    report = get_monthly_attendance_report(db=db, month=month, search=search)
    year = report["year"]
    month_num = report["month_number"]
    day_columns: list[int] = report["day_columns"]
    rows = report["rows"]
    display_month, file_month = _month_label(year, month_num)

    wb = Workbook()
    ws = wb.active
    ws.title = "Monthly Attendance"

    headers = ["Customer", "Account No.", *[str(d) for d in day_columns], "Monthly Total"]
    header_row = _write_title_and_header(
        ws,
        title="Annai Finance — Monthly Account Payment Attendance",
        subtitle=f"Month: {display_month}  |  '-' = Leave  |  Blank = No collection or leave",
        headers=headers,
    )

    total_col_idx = len(headers)
    for col_idx in range(3, total_col_idx):
        ws.cell(row=header_row, column=col_idx).alignment = Alignment(
            vertical="center", horizontal="center"
        )
    ws.cell(row=header_row, column=total_col_idx).alignment = Alignment(
        vertical="center", horizontal="right"
    )

    day_totals: dict[int, Decimal] = {d: ZERO_MONEY for d in day_columns}
    grand_total = ZERO_MONEY

    row_idx = header_row + 1
    for row in rows:
        ws.cell(row=row_idx, column=1, value=row["customer_name"])
        acc_label = f"#{row['account_number']}" + (
            " (Closed)" if row["account_status"] == "CLOSED" else ""
        )
        ws.cell(row=row_idx, column=2, value=acc_label)

        for offset, day in enumerate(day_columns):
            col_idx = 3 + offset
            val = row["daily_values"].get(day)
            cell = ws.cell(row=row_idx, column=col_idx)
            if val == "-":
                cell.value = "-"
                cell.fill = LEAVE_FILL
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif val is not None:
                dec_val = _money(val)
                cell.value = float(dec_val)
                cell.number_format = CURRENCY_FMT
                cell.alignment = Alignment(horizontal="right", vertical="center")
                day_totals[day] += dec_val
            else:
                cell.value = None
                cell.alignment = Alignment(horizontal="center", vertical="center")

        row_total = _money(row["row_total"])
        grand_total += row_total
        c_rt = ws.cell(row=row_idx, column=total_col_idx, value=float(row_total))
        c_rt.number_format = CURRENCY_FMT
        c_rt.alignment = Alignment(horizontal="right", vertical="center")
        c_rt.font = Font(bold=True)
        row_idx += 1

    last_col_letter = get_column_letter(total_col_idx)
    if row_idx > header_row + 1:
        ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{row_idx - 1}"
    else:
        ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{header_row}"

    ws.cell(row=row_idx, column=1, value="TOTAL")
    for offset, day in enumerate(day_columns):
        col_idx = 3 + offset
        day_sum = _money(day_totals[day])
        if day_sum > ZERO_MONEY:
            cell = ws.cell(row=row_idx, column=col_idx, value=float(day_sum))
            cell.number_format = CURRENCY_FMT
            cell.alignment = Alignment(horizontal="right", vertical="center")
    c_grand = ws.cell(row=row_idx, column=total_col_idx, value=float(_money(grand_total)))
    c_grand.number_format = CURRENCY_FMT
    c_grand.alignment = Alignment(horizontal="right", vertical="center")
    _style_total_row(ws, row_idx, total_col_idx)

    # Freeze Customer + Account No. columns and header row
    ws.freeze_panes = f"C{header_row + 1}"
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 14
    for offset in range(len(day_columns)):
        ws.column_dimensions[get_column_letter(3 + offset)].width = 11
    ws.column_dimensions[last_col_letter].width = 16

    filename = f"Annai_Monthly_Attendance_{file_month}.xlsx"
    return _workbook_to_bytes(wb), filename


# --------------------------------------------------
# Export 3 — Monthly Lending Registry Excel
# --------------------------------------------------


def build_lending_registry_excel(
    db: Session,
    month: str | None = None,
    search: str | None = None,
) -> tuple[bytes, str]:
    if not month:
        today = get_ist_today()
        month = f"{today.year:04d}-{today.month:02d}"

    month_start, next_month_start, year, month_num, _ = parse_month_bounds(month)
    display_month, file_month = _month_label(year, month_num)

    # Read directly from LoanCycle to include mobile & cycle_number (Loan No.)
    # without altering the JSON lending registry response contract.
    rows = db.execute(
        select(
            LoanCycle.reference_year,
            LoanCycle.reference_number,
            LoanCycle.disbursement_date,
            Customer.full_name.label("customer_name"),
            Customer.mobile_number.label("mobile_number"),
            Account.account_number.label("account_number"),
            LoanCycle.cycle_number,
            LoanCycle.principal_amount,
            LoanCycle.interest_rate,
            LoanCycle.upfront_interest,
            LoanCycle.net_handover_amount,
            LoanCycle.duration_days,
        )
        .join(Account, Account.id == LoanCycle.account_id)
        .join(Customer, Customer.id == Account.customer_id)
        .where(
            LoanCycle.disbursement_date >= month_start,
            LoanCycle.disbursement_date < next_month_start,
        )
        .order_by(
            LoanCycle.disbursement_date.asc(),
            LoanCycle.reference_year.asc().nulls_last(),
            LoanCycle.reference_number.asc().nulls_last(),
            Customer.full_name.asc(),
            Account.account_number.asc(),
        )
    ).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Monthly Lendings"

    headers = [
        "Reference No.",
        "Disbursement Date",
        "Customer",
        "Mobile",
        "Account No.",
        "Loan No.",
        "Principal",
        "Interest Rate",
        "Interest Amount",
        "Net Handover",
        "Duration (Days)",
    ]
    header_row = _write_title_and_header(
        ws,
        title="Annai Finance — Monthly Loan Lending Registry",
        subtitle=f"Month: {display_month}",
        headers=headers,
    )

    for col_idx in (7, 8, 9, 10, 11):
        ws.cell(row=header_row, column=col_idx).alignment = Alignment(
            vertical="center", horizontal="right"
        )

    total_principal = ZERO_MONEY
    total_interest = ZERO_MONEY
    total_handover = ZERO_MONEY

    row_idx = header_row + 1
    for row in rows:
        if search and not _matches_account_search(
            search,
            row.customer_name,
            row.account_number,
            row.mobile_number,
        ):
            continue

        ref_str = (
            f"{row.reference_year}/{row.reference_number:03d}"
            if row.reference_year is not None and row.reference_number is not None
            else "—"
        )
        principal = _money(row.principal_amount)
        interest = _money(row.upfront_interest)
        handover = _money(row.net_handover_amount)

        total_principal += principal
        total_interest += interest
        total_handover += handover

        ws.cell(row=row_idx, column=1, value=ref_str)

        c_date = ws.cell(row=row_idx, column=2, value=row.disbursement_date)
        c_date.number_format = DATE_FMT

        ws.cell(row=row_idx, column=3, value=row.customer_name)
        ws.cell(row=row_idx, column=4, value=row.mobile_number or "")
        ws.cell(row=row_idx, column=5, value=f"#{row.account_number}")
        ws.cell(row=row_idx, column=6, value=row.cycle_number)

        c_prin = ws.cell(row=row_idx, column=7, value=float(principal))
        c_prin.number_format = CURRENCY_FMT
        c_prin.alignment = Alignment(horizontal="right", vertical="center")

        c_rate = ws.cell(
            row=row_idx,
            column=8,
            value=float(Decimal(row.interest_rate) / Decimal("100")),
        )
        c_rate.number_format = PCT_FMT
        c_rate.alignment = Alignment(horizontal="right", vertical="center")

        c_int = ws.cell(row=row_idx, column=9, value=float(interest))
        c_int.number_format = CURRENCY_FMT
        c_int.alignment = Alignment(horizontal="right", vertical="center")

        c_hand = ws.cell(row=row_idx, column=10, value=float(handover))
        c_hand.number_format = CURRENCY_FMT
        c_hand.alignment = Alignment(horizontal="right", vertical="center")

        c_dur = ws.cell(row=row_idx, column=11, value=row.duration_days)
        c_dur.alignment = Alignment(horizontal="right", vertical="center")
        row_idx += 1

    last_col_letter = get_column_letter(len(headers))
    if row_idx > header_row + 1:
        ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{row_idx - 1}"
    else:
        ws.auto_filter.ref = f"A{header_row}:{last_col_letter}{header_row}"

    ws.cell(row=row_idx, column=1, value="TOTAL")
    for col_idx, val in (
        (7, total_principal),
        (9, total_interest),
        (10, total_handover),
    ):
        cell = ws.cell(row=row_idx, column=col_idx, value=float(_money(val)))
        cell.number_format = CURRENCY_FMT
        cell.alignment = Alignment(horizontal="right", vertical="center")
    _style_total_row(ws, row_idx, len(headers))

    ws.freeze_panes = f"A{header_row + 1}"
    widths = [15, 16, 26, 15, 12, 10, 16, 13, 16, 16, 15]
    for col_idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    filename = f"Annai_Monthly_Lendings_{file_month}.xlsx"
    return _workbook_to_bytes(wb), filename
