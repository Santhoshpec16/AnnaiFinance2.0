from uuid import UUID
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.customer import Customer
from app.models.loan_cycle import LoanCycle
from app.models.closure import Closure
from app.models.collection_transaction import CollectionTransaction

from app.schemas.account import (
    AccountCreate,
    AccountUpdate,
    AccountDetailsResponse,
    AccountCustomerSummary,
    AccountFinancialSummary,
    LoanCycleHistoricalSummary,
    LoanCycleHistoryItem,
    ClosureSummary,
)

from app.services.audit_service import add_audit_log
from datetime import date
# from app.models.collection_transaction import CollectionTransaction
# from app.models.closure import Closure

from app.schemas.loan_cycle import (
    AccountClosureVerificationResponse,
    AccountClosureRequest,
    AccountClosureResponse,
)

from app.services.loan_cycle_service import (
    verify_account_closure,
    process_account_closure,
    allocate_loan_reference_number,
)
from app.services.collection_financial_service import (
    get_effective_total_collected,
    get_effective_leave_days,
    get_actual_completion_date,
)

# --------------------------------------------------
# 1. CREATE ACCOUNT + INITIAL LOAN CYCLE
# --------------------------------------------------

def create_account(
    db: Session,
    account_data: AccountCreate,
    modified_by: UUID,
) -> Account:

    try:
        # --------------------------------------------------
        # STEP 1: Lock and validate customer
        # --------------------------------------------------

        customer = db.scalar(
            select(Customer)
            .where(Customer.id == account_data.customer_id)
            .with_for_update()
        )

        if customer is None:
            raise ValueError("Customer not found.")

        if customer.status != "ACTIVE":
            raise ValueError(
                "Accounts can only be created for ACTIVE customers."
            )

        # --------------------------------------------------
        # STEP 2: Assign account number
        # --------------------------------------------------

        if account_data.assignment_method == "AUTO":

            # Retrieve account numbers currently occupied
            # by ACTIVE accounts belonging to this customer.
            occupied_numbers = set(
                db.scalars(
                    select(Account.account_number).where(
                        Account.customer_id == customer.id,
                        Account.status == "ACTIVE",
                    )
                ).all()
            )

            # Assign the smallest available positive number.
            account_number = 1

            while account_number in occupied_numbers:
                account_number += 1

        else:

            account_number = account_data.account_number

            # Defensive validation in case the service is
            # called without going through the Pydantic schema.
            if account_number is None or account_number <= 0:
                raise ValueError(
                    "A valid positive account number is required "
                    "for manual assignment."
                )

            # Reject only if the number is occupied by an
            # ACTIVE account belonging to this customer.
            existing_account = db.scalar(
                select(Account.id).where(
                    Account.customer_id == customer.id,
                    Account.account_number == account_number,
                    Account.status == "ACTIVE",
                )
            )

            if existing_account is not None:
                raise ValueError(
                    f"Account number {account_number} "
                    "is already assigned to an active account "
                    "for this customer."
                )
        # --------------------------------------------------
        # STEP 3: Create permanent account
        # --------------------------------------------------

        account = Account(
            customer_id=customer.id,
            account_number=account_number,
            notes=account_data.notes,
        )

        db.add(account)
        db.flush()

        # --------------------------------------------------
        # STEP 4: Calculate initial loan financial values
        # --------------------------------------------------

        loan_data = account_data.initial_loan
        if loan_data.disbursement_date > date.today():
            raise ValueError(
                "Disbursement date cannot be in the future."
            )

        principal = loan_data.principal_amount
        duration = loan_data.duration_days
        interest_rate = loan_data.interest_rate

        upfront_interest = (
            principal * Decimal(interest_rate) / Decimal("100")
        ).quantize(Decimal("0.01"))

        net_handover_amount = (
            principal - upfront_interest
        ).quantize(Decimal("0.01"))

        daily_collection_amount = (
            principal / Decimal(duration)
        ).quantize(Decimal("0.01"))

        reference_year = loan_data.disbursement_date.year

        reference_number = allocate_loan_reference_number(
            db,
            reference_year,
        )

        # --------------------------------------------------
        # STEP 5: Create initial loan cycle
        # --------------------------------------------------

        loan_cycle = LoanCycle(
            account_id=account.id,
            cycle_number=1,
            reference_year=reference_year,
            reference_number=reference_number,

            principal_amount=principal,
            duration_days=duration,
            interest_rate=interest_rate,

            upfront_interest=upfront_interest,
            net_handover_amount=net_handover_amount,

            disbursement_date=loan_data.disbursement_date,
            disbursement_method=loan_data.disbursement_method,

            daily_collection_amount=daily_collection_amount,

            status="ACTIVE",
            created_by=modified_by,
        )

        db.add(loan_cycle)
        db.flush()

        # --------------------------------------------------
        # STEP 6: Audit account creation
        # --------------------------------------------------

        add_audit_log(
            db,
            record_type="ACCOUNT",
            record_id=account.id,
            action="CREATE",
            modified_by=modified_by,
            new_values={
                "customer_id": str(customer.id),
                "account_number": account_number,
                "assignment_method": account_data.assignment_method,
                "notes": account.notes,
                "initial_loan_cycle_id": str(loan_cycle.id),
            },
        )

        # --------------------------------------------------
        # STEP 7: Audit initial loan cycle creation
        # --------------------------------------------------

        add_audit_log(
            db,
            record_type="LOAN_CYCLE",
            record_id=loan_cycle.id,
            action="CREATE",
            modified_by=modified_by,
            new_values={
                "account_id": str(account.id),
                "cycle_number": 1,
                "reference_year": reference_year,
                "reference_number": reference_number,
                "principal_amount": str(principal),
                "duration_days": duration,
                "interest_rate": interest_rate,
                "upfront_interest": str(upfront_interest),
                "net_handover_amount": str(net_handover_amount),
                "daily_collection_amount": str(
                    daily_collection_amount
                ),
                "disbursement_date": (
                    loan_data.disbursement_date.isoformat()
                ),
                "disbursement_method": (
                    loan_data.disbursement_method
                ),
                "status": "ACTIVE",
            },
        )

        # --------------------------------------------------
        # STEP 8: Commit everything together
        # --------------------------------------------------

        db.commit()
        db.refresh(account)

        return account

    except Exception:
        db.rollback()
        raise


# --------------------------------------------------
# 2. GET ALL ACCOUNTS
# --------------------------------------------------

def get_all_accounts(db: Session) -> list[Account]:

    statement = (
        select(Account)
        .order_by(Account.created_at.desc())
    )

    return list(db.scalars(statement).all())


# --------------------------------------------------
# 3. GET ACCOUNT BY ID
# --------------------------------------------------

def get_account_by_id(
    db: Session,
    account_id: UUID,
) -> Account | None:

    return db.get(Account, account_id)


# --------------------------------------------------
# 4. GET CUSTOMER ACCOUNTS
# --------------------------------------------------

def get_customer_accounts(
    db: Session,
    customer_id: UUID,
) -> list[Account]:

    # Verify that the customer exists
    customer = db.scalar(
        select(Customer.id).where(Customer.id == customer_id)
    )

    if customer is None:
        raise ValueError("Customer not found.")

    # Retrieve all accounts belonging to the customer
    statement = (
        select(Account)
        .where(Account.customer_id == customer_id)
        .order_by(Account.account_number.asc())
    )

    return list(db.scalars(statement).all())


# --------------------------------------------------
# 5. UPDATE ACCOUNT
# --------------------------------------------------

def update_account(
    db: Session,
    account_id: UUID,
    account_data: AccountUpdate,
    modified_by: UUID,
) -> Account | None:

    try:
        account = db.scalar(
            select(Account)
            .where(Account.id == account_id)
            .with_for_update()
        )

        if account is None:
            return None

        update_data = account_data.model_dump(
            exclude_unset=True
        )

        old_values = {}
        new_values = {}

        for field, new_value in update_data.items():

            old_value = getattr(account, field)

            if old_value != new_value:

                old_values[field] = old_value
                new_values[field] = new_value

                setattr(account, field, new_value)

        # Avoid unnecessary audit entries.
        if not new_values:
            db.rollback()
            return account

        add_audit_log(
            db,
            record_type="ACCOUNT",
            record_id=account.id,
            action="UPDATE",
            modified_by=modified_by,
            old_values=old_values,
            new_values=new_values,
        )

        db.commit()
        db.refresh(account)

        return account

    except Exception:
        db.rollback()
        raise

# --------------------------------------------------
# 6. GET COMPLETE ACCOUNT DETAILS
# --------------------------------------------------

def _compute_cycle_core_metrics(
    db: Session,
    cycle: LoanCycle,
) -> dict:
    """
    Compute correction-aware financial metrics for a single LoanCycle.
    """

    total_collected = get_effective_total_collected(
        db,
        cycle.id,
    )

    principal = Decimal(
        str(cycle.principal_amount)
    ).quantize(Decimal("0.01"))

    daily_collection = Decimal(
        str(cycle.daily_collection_amount)
    ).quantize(Decimal("0.01"))

    outstanding = (
        principal - total_collected
    ).quantize(Decimal("0.01"))

    # Validate financial data integrity.
    if total_collected < Decimal("0.00"):
        raise RuntimeError(
            "Financial data integrity error: "
            "total collected cannot be negative."
        )

    if total_collected > principal:
        raise RuntimeError(
            "Financial data integrity error: "
            "total collected exceeds loan principal."
        )

    if daily_collection <= Decimal("0.00"):
        raise RuntimeError(
            "Financial data integrity error: "
            "daily collection must be greater than zero."
        )

    total_leave_days = get_effective_leave_days(
        db,
        cycle.id,
    )

    actual_completion_date = get_actual_completion_date(
        db,
        cycle.id,
        principal,
    )

    actual_repayment_duration_days = (
        (actual_completion_date - cycle.disbursement_date).days
        if actual_completion_date is not None
        else None
    )

    return {
        "principal": principal,
        "daily_collection": daily_collection,
        "total_collected": total_collected,
        "outstanding": outstanding,
        "total_leave_days": total_leave_days,
        "actual_completion_date": actual_completion_date,
        "actual_repayment_duration_days": (
            actual_repayment_duration_days
        ),
    }


def _build_cycle_historical_summary(
    cycle: LoanCycle,
    closure: Closure | None,
    core: dict,
    reference_today: date,
) -> LoanCycleHistoricalSummary:
    """
    Build historical/reference financial metrics for a LoanCycle.

    Historical CLOSED cycles never use today's date as completion
    or elapsed span; they derive elapsed days from actual_completion_date
    or fall back to closure.closure_date when closed incomplete.
    """

    if cycle.status == "ACTIVE":
        elapsed_days = (
            reference_today - cycle.disbursement_date
        ).days
        days_beyond_duration = max(
            0,
            elapsed_days - cycle.duration_days,
        )
    elif core["actual_completion_date"] is not None:
        elapsed_days = core["actual_repayment_duration_days"]
        days_beyond_duration = max(
            0,
            elapsed_days - cycle.duration_days,
        )
    elif closure is not None:
        elapsed_days = (
            closure.closure_date - cycle.disbursement_date
        ).days
        days_beyond_duration = max(
            0,
            elapsed_days - cycle.duration_days,
        )
    else:
        elapsed_days = None
        days_beyond_duration = None

    return LoanCycleHistoricalSummary(
        principal_amount=core["principal"],
        daily_collection_amount=core["daily_collection"],
        duration_days=cycle.duration_days,
        disbursement_date=cycle.disbursement_date,
        total_collected=core["total_collected"],
        outstanding_principal=core["outstanding"],
        actual_elapsed_days=elapsed_days,
        days_beyond_duration=days_beyond_duration,
        total_leave_days=core["total_leave_days"],
        actual_completion_date=core["actual_completion_date"],
        actual_repayment_duration_days=(
            core["actual_repayment_duration_days"]
        ),
    )


def get_account_details(
    db: Session,
    account_id: UUID,
) -> AccountDetailsResponse | None:

    # --------------------------------------------------
    # STEP 1: Retrieve account
    # --------------------------------------------------

    account = db.get(Account, account_id)

    if account is None:
        return None

    # --------------------------------------------------
    # STEP 2: Retrieve associated customer
    # --------------------------------------------------

    customer = db.get(Customer, account.customer_id)

    if customer is None:
        return None

    # --------------------------------------------------
    # STEP 3: Retrieve all LoanCycles
    # --------------------------------------------------

    loan_cycles = list(
        db.scalars(
            select(LoanCycle)
            .where(LoanCycle.account_id == account.id)
            .order_by(LoanCycle.cycle_number.asc())
        ).all()
    )

    # --------------------------------------------------
    # STEP 4: Retrieve closure records
    # --------------------------------------------------

    closures_by_cycle = {}

    if loan_cycles:

        cycle_ids = [cycle.id for cycle in loan_cycles]

        closures = list(
            db.scalars(
                select(Closure)
                .where(Closure.loan_cycle_id.in_(cycle_ids))
            ).all()
        )

        closures_by_cycle = {
            closure.loan_cycle_id: closure
            for closure in closures
        }

    # --------------------------------------------------
    # STEP 5: Build LoanCycle history & per-cycle metrics
    # --------------------------------------------------

    reference_today = date.today()
    loan_cycle_history = []
    core_metrics_by_cycle = {}

    for cycle in loan_cycles:

        closure = closures_by_cycle.get(cycle.id)

        closure_summary = (
            ClosureSummary.model_validate(closure)
            if closure is not None
            else None
        )

        core = _compute_cycle_core_metrics(db, cycle)
        core_metrics_by_cycle[cycle.id] = core

        historical_summary = _build_cycle_historical_summary(
            cycle=cycle,
            closure=closure,
            core=core,
            reference_today=reference_today,
        )

        loan_cycle_history.append(
            LoanCycleHistoryItem(
                loan_cycle=cycle,
                closure=closure_summary,
                financial_summary=historical_summary,
            )
        )

    # --------------------------------------------------
    # STEP 6: Identify active LoanCycle
    # --------------------------------------------------

    current_cycle = next(
        (
            cycle
            for cycle in loan_cycles
            if cycle.status == "ACTIVE"
        ),
        None,
    )

    financial_summary = None

    # --------------------------------------------------
    # STEP 7: Calculate financial summary
    # --------------------------------------------------

    if current_cycle is not None:

        core = core_metrics_by_cycle[current_cycle.id]
        principal = core["principal"]
        daily_collection = core["daily_collection"]
        total_collected = core["total_collected"]
        outstanding = core["outstanding"]

        # --------------------------------------------------
        # STEP 8: Calculate repayment progress
        # --------------------------------------------------

        actual_elapsed_days = (
            reference_today - current_cycle.disbursement_date
        ).days

        actual_remaining_days = max(
            0,
            current_cycle.duration_days - actual_elapsed_days,
        )

        days_beyond_duration = max(
            0,
            actual_elapsed_days - current_cycle.duration_days,
        )

        amount_wise_remaining_days = (
            outstanding / daily_collection
        ).quantize(Decimal("0.01"))

        progress_difference = (
            amount_wise_remaining_days
            - Decimal(actual_remaining_days)
        ).quantize(Decimal("0.01"))

        if progress_difference > 0:
            progress_status = "BEHIND"

        elif progress_difference < 0:
            progress_status = "AHEAD"

        else:
            progress_status = "ON_TRACK"

        financial_summary = AccountFinancialSummary(
            principal_amount=principal,
            daily_collection_amount=daily_collection,
            total_collected=total_collected,
            outstanding_principal=outstanding,
            duration_days=current_cycle.duration_days,

            actual_elapsed_days=actual_elapsed_days,
            actual_remaining_days=actual_remaining_days,
            days_beyond_duration=days_beyond_duration,

            amount_wise_remaining_days=amount_wise_remaining_days,
            progress_difference_days=progress_difference,
            progress_status=progress_status,

            total_leave_days=core["total_leave_days"],

            actual_completion_date=core["actual_completion_date"],
            actual_repayment_duration_days=(
                core["actual_repayment_duration_days"]
            ),
        )

    # --------------------------------------------------
    # STEP 9: Build complete Account Details response
    # --------------------------------------------------

    return AccountDetailsResponse(
        account=account,
        customer=customer,
        current_loan_cycle=current_cycle,
        financial_summary=financial_summary,
        loan_cycle_history=loan_cycle_history,
    )

