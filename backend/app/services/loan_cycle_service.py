from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.loan_cycle import LoanCycle
from app.models.closure import Closure
from app.models.collection_transaction import CollectionTransaction

from app.schemas.loan_cycle import LoanCycleRenewalCreate
from app.services.audit_service import add_audit_log

from app.services.collection_financial_service import (
    get_effective_total_collected,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models.loan_reference_counter import LoanReferenceCounter

def allocate_loan_reference_number(
    db: Session,
    reference_year: int,
) -> int:
    """
    Atomically allocate the next annual loan reference number.

    Must run inside the caller's existing transaction.
    Does not commit or rollback.
    """

    statement = (
        pg_insert(LoanReferenceCounter)
        .values(
            reference_year=reference_year,
            last_number=1,
        )
        .on_conflict_do_update(
            index_elements=[
                LoanReferenceCounter.reference_year
            ],
            set_={
                "last_number": (
                    LoanReferenceCounter.last_number + 1
                )
            },
        )
        .returning(LoanReferenceCounter.last_number)
    )

    return db.scalar(statement)

# ==================================================
# 1. COMMON VALIDATION
# ==================================================

def _lock_and_validate_active_cycle(
    db: Session,
    account_id: UUID,
):
    """
    Lock Account and its active LoanCycle.
    Verify that the loan is completely repaid.
    """

    account = db.scalar(
        select(Account)
        .where(Account.id == account_id)
        .with_for_update()
    )

    if account is None:
        raise ValueError("Account not found.")

    if account.status != "ACTIVE":
        raise ValueError("This account is already closed.")

    active_cycle = db.scalar(
        select(LoanCycle)
        .where(
            LoanCycle.account_id == account.id,
            LoanCycle.status == "ACTIVE",
        )
        .with_for_update()
    )

    if active_cycle is None:
        raise ValueError("No active LoanCycle found.")

    total_collected = get_effective_total_collected(
        db,
        active_cycle.id,
    )

    principal = Decimal(
        str(active_cycle.principal_amount)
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

    if outstanding < Decimal("0.00"):
        raise RuntimeError(
            "Financial data integrity error: "
            "collected amount exceeds loan principal."
        )

    # Verify complete repayment.
    if outstanding != Decimal("0.00"):
        raise ValueError(
            "Account cannot be closed or renewed. "
            f"Outstanding amount: ₹{outstanding}"
        )

    return account, active_cycle, total_collected, outstanding


# ==================================================
# 2. VERIFY ACCOUNT CLOSURE
# ==================================================

def verify_account_closure(
    db: Session,
    account_id: UUID,
):
    """
    Read-only verification of account closure eligibility.

    Does not lock or modify database records.
    The processing function independently locks
    and revalidates before executing closure or renewal.
    """

    # ------------------------------------------
    # STEP 1: Retrieve account
    # ------------------------------------------

    account = db.scalar(
        select(Account).where(
            Account.id == account_id
        )
    )

    if account is None:
        raise ValueError("Account not found.")

    if account.status != "ACTIVE":
        raise ValueError("This account is already closed.")

    # ------------------------------------------
    # STEP 2: Retrieve active LoanCycle
    # ------------------------------------------

    active_cycle = db.scalar(
        select(LoanCycle).where(
            LoanCycle.account_id == account.id,
            LoanCycle.status == "ACTIVE",
        )
    )

    if active_cycle is None:
        raise ValueError("No active LoanCycle found.")

    # ------------------------------------------
    # STEP 3: Calculate outstanding principal
    # ------------------------------------------

    total_collected = get_effective_total_collected(
        db,
        active_cycle.id,
    )

    principal = Decimal(
        str(active_cycle.principal_amount)
    ).quantize(Decimal("0.01"))

    outstanding = (
        principal - total_collected
    ).quantize(Decimal("0.01"))

    # ------------------------------------------
    # STEP 4: Validate financial consistency
    # ------------------------------------------

    if total_collected < Decimal("0.00"):
        raise RuntimeError(
            "Financial data integrity error: "
            "total collected cannot be negative."
        )

    if outstanding < Decimal("0.00"):
        raise RuntimeError(
            "Financial data integrity error: "
            "collected amount exceeds loan principal."
        )

    # ------------------------------------------
    # STEP 5: Determine eligibility
    # ------------------------------------------

    eligible = outstanding == Decimal("0.00")

    available_actions = (
        ["COMPLETELY_CLOSED", "RENEWED"]
        if eligible
        else []
    )

    # ------------------------------------------
    # STEP 6: Return verification response
    # ------------------------------------------

    return {
        "account_id": str(account.id),
        "account_number": account.account_number,
        "account_status": account.status,

        "loan_cycle_id": str(active_cycle.id),
        "cycle_number": active_cycle.cycle_number,
        "loan_cycle_status": active_cycle.status,

        "principal_amount": str(principal),
        "total_collected": str(total_collected),
        "outstanding_amount": str(outstanding),

        "duration_days": active_cycle.duration_days,
        "interest_rate": active_cycle.interest_rate,

        "eligible_for_closure": eligible,
        "available_actions": available_actions,
    }

# ==================================================
# 3. PROCESS OWNER-CONFIRMED CLOSURE OR RENEWAL
# ==================================================

def process_account_closure(
    db: Session,
    account_id: UUID,
    closure_type: str,
    modified_by: UUID,
    notes: str | None = None,
    renewal_data: LoanCycleRenewalCreate | None = None,
):
    """
    Process the owner's explicit decision.

    COMPLETELY_CLOSED:
        Close LoanCycle and permanent Account.

    RENEWED:
        Close previous LoanCycle and create
        a new cycle with inherited loan terms.

    All database operations are committed together.
    """

    try:

        # ------------------------------------------
        # STEP 1: Validate owner's decision
        # ------------------------------------------

        if closure_type not in (
            "COMPLETELY_CLOSED",
            "RENEWED",
        ):
            raise ValueError(
                "Invalid closure decision."
            )

        if closure_type == "RENEWED" and renewal_data is None:
            raise ValueError(
                "Renewal details are required."
            )

        if closure_type == "COMPLETELY_CLOSED" and renewal_data is not None:
            raise ValueError(
                "Renewal details must not be supplied for complete closure."
            )

        # ------------------------------------------
        # STEP 2: Lock and revalidate account
        # ------------------------------------------

        account, previous_cycle, total_collected, outstanding = (
            _lock_and_validate_active_cycle(
                db,
                account_id,
            )
        )

        # ------------------------------------------
        # STEP 3: Verify no existing closure
        # ------------------------------------------

        existing_closure = db.scalar(
            select(Closure)
            .where(
                Closure.loan_cycle_id == previous_cycle.id
            )
        )

        if existing_closure is not None:
            raise ValueError(
                "A closure record already exists for this cycle."
            )

        # ------------------------------------------
        # STEP 4: Capture previous values
        # ------------------------------------------

        old_cycle_values = {
            "status": previous_cycle.status,
            "account_id": str(account.id),
            "cycle_number": previous_cycle.cycle_number,
            "principal_amount": str(
                previous_cycle.principal_amount
            ),
            "outstanding_amount": str(outstanding),
        }

        # ------------------------------------------
        # STEP 5: Close previous LoanCycle
        # ------------------------------------------

        previous_cycle.status = "CLOSED"

        closure = Closure(
            loan_cycle_id=previous_cycle.id,
            closure_type=closure_type,
            closure_date=date.today(),
            notes=notes,
            closed_by=modified_by,
        )

        db.add(closure)
        db.flush()

        add_audit_log(
            db,
            record_type="LOAN_CYCLE",
            record_id=previous_cycle.id,
            action="LOAN_CYCLE_CLOSED",
            modified_by=modified_by,
            old_values=old_cycle_values,
            new_values={
                "status": "CLOSED",
                "closure_type": closure_type,
            },
            reason=notes,
        )

        # ------------------------------------------
        # STEP 6A: COMPLETELY CLOSE ACCOUNT
        # ------------------------------------------

        if closure_type == "COMPLETELY_CLOSED":

            account.status = "CLOSED"

            add_audit_log(
                db,
                record_type="ACCOUNT",
                record_id=account.id,
                action="ACCOUNT_COMPLETELY_CLOSED",
                modified_by=modified_by,
                old_values={
                    "status": "ACTIVE",
                },
                new_values={
                    "status": "CLOSED",
                },
                reason=notes,
            )

            result = {
                "account_id": str(account.id),
                "account_status": "CLOSED",
                "closure_type": "COMPLETELY_CLOSED",
                "previous_cycle_id": str(previous_cycle.id),
                "new_cycle_id": None,
            }

        # ------------------------------------------
        # STEP 6B: RENEW ACCOUNT
        # ------------------------------------------

        else:

            if renewal_data.disbursement_date > date.today():
                raise ValueError(
                    "Disbursement date cannot be in the future."
                )

            principal = Decimal(
                str(previous_cycle.principal_amount)
            )

            duration = previous_cycle.duration_days
            interest_rate = previous_cycle.interest_rate

            upfront_interest = (
                principal
                * Decimal(interest_rate)
                / Decimal("100")
            ).quantize(Decimal("0.01"))

            net_handover_amount = (
                principal - upfront_interest
            ).quantize(Decimal("0.01"))

            daily_collection_amount = (
                principal / Decimal(duration)
            )

            if daily_collection_amount != daily_collection_amount.to_integral_value():
                raise ValueError(
                    "Inherited terms produce an invalid daily collection amount."
                )

            daily_collection_amount = daily_collection_amount.quantize(
                Decimal("0.01")
            )

            reference_year = renewal_data.disbursement_date.year

            reference_number = allocate_loan_reference_number(
                db,
                reference_year,
            )

            new_cycle = LoanCycle(
                account_id=account.id,
                cycle_number=previous_cycle.cycle_number + 1,
                reference_year=reference_year,
                reference_number=reference_number,

                principal_amount=principal,
                duration_days=duration,
                interest_rate=interest_rate,

                upfront_interest=upfront_interest,
                net_handover_amount=net_handover_amount,

                disbursement_date=renewal_data.disbursement_date,
                disbursement_method=renewal_data.disbursement_method,

                daily_collection_amount=daily_collection_amount,

                status="ACTIVE",
                created_by=modified_by,
            )

            db.add(new_cycle)
            db.flush()

            add_audit_log(
                db,
                record_type="LOAN_CYCLE",
                record_id=new_cycle.id,
                action="RENEWAL_CREATE",
                modified_by=modified_by,
                new_values={
                    "account_id": str(account.id),
                    "previous_cycle_id": str(previous_cycle.id),
                    "cycle_number": new_cycle.cycle_number,
                    "reference_year": reference_year,
                    "reference_number": reference_number,
                    "principal_amount": str(principal),
                    "duration_days": duration,
                    "interest_rate": interest_rate,
                    "upfront_interest": str(upfront_interest),
                    "net_handover_amount": str(
                        net_handover_amount
                    ),
                    "daily_collection_amount": str(
                        daily_collection_amount
                    ),
                    "disbursement_date": (
                        renewal_data.disbursement_date.isoformat()
                    ),
                    "disbursement_method": (
                        renewal_data.disbursement_method
                    ),
                    "status": "ACTIVE",
                },
            )

            result = {
                "account_id": str(account.id),
                "account_status": "ACTIVE",
                "closure_type": "RENEWED",
                "previous_cycle_id": str(previous_cycle.id),
                "new_cycle_id": str(new_cycle.id),
                "new_cycle_number": new_cycle.cycle_number,
                "reference_year": reference_year,
                "reference_number": reference_number,
                "principal_amount": str(principal),
                "duration_days": duration,
                "interest_rate": interest_rate,
            }

        # ------------------------------------------
        # STEP 7: COMMIT COMPLETE TRANSACTION
        # ------------------------------------------

        db.commit()

        return result

    except Exception:
        db.rollback()
        raise