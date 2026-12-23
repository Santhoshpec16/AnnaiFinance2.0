import uuid

from uuid import UUID

from sqlalchemy import select, delete, func
from sqlalchemy.orm import Session

from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

from datetime import date, timedelta
from decimal import Decimal

from app.db.database import engine, SessionLocal

from app.models.owner import Owner
from app.models.customer import Customer
from app.models.account import Account
from app.models.loan_cycle import LoanCycle
from app.models.audit_log import AuditLog
from app.models.closure import Closure

from app.models.collection_batch import CollectionBatch
from app.models.collection_transaction import CollectionTransaction
from app.models.collection_transaction_correction import (
    CollectionTransactionCorrection,
)
from app.models.daily_account_status import DailyAccountStatus

from app.schemas.customer import (
    CustomerCreate,
    CustomerUpdate,
    CustomerStatusUpdate,
)

from app.schemas.account import (
    AccountCreate,
    AccountUpdate,
)

from app.schemas.loan_cycle import LoanCycleRenewalCreate

from app.services.customer_service import (
    create_customer,
    get_all_customers,
    get_customer_by_id,
    update_customer,
    update_customer_status,
)

from app.services.account_service import (
    create_account,
    get_all_accounts,
    get_account_by_id,
    get_customer_accounts,
    update_account,
    get_account_details,
)

from app.services.loan_cycle_service import (
    verify_account_closure,
    process_account_closure,
)

from app.services.daily_collection_service import (
    get_daily_collection_list,
    get_customer_daily_collection,
)

from app.services.collection_financial_service import (
    get_effective_total_collected,
)

def test_customer_service():

    customer_id = None

    print("\n====================================")
    print(" CUSTOMER SERVICE INTEGRATION TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        # Start an outer transaction.
        outer_transaction = connection.begin()

        # Service-level commits will use savepoints.
        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find an active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None, "No active owner found."

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Customer registration
            # ---------------------------------

            # Generate a random 10-digit number.
            mobile = "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)

            customer_data = CustomerCreate(
                full_name="AnnaiFinance Test Customer",
                mobile_number=mobile,
                area="Chennai",
                notes="Temporary internal test",
            )

            customer = create_customer(
                db,
                customer_data,
                owner.id,
            )

            customer_id = customer.id

            assert customer.full_name == "AnnaiFinance Test Customer"
            assert customer.mobile_number == mobile
            assert customer.status == "ACTIVE"

            print("[PASS] Customer registration.")

            # ---------------------------------
            # 3. Duplicate mobile rejection
            # ---------------------------------

            duplicate_data = CustomerCreate(
                full_name="Duplicate Test Customer",
                mobile_number=mobile,
                area="Chennai",
            )

            try:

                create_customer(
                    db,
                    duplicate_data,
                    owner.id,
                )

                raise AssertionError(
                    "Duplicate mobile number was accepted."
                )

            except ValueError as error:

                assert "already exists" in str(error)

                print("[PASS] Duplicate mobile rejection.")

            # ---------------------------------
            # 4. Retrieve customer by ID
            # ---------------------------------

            fetched_customer = get_customer_by_id(
                db,
                customer.id,
            )

            assert fetched_customer is not None
            assert fetched_customer.id == customer.id

            print("[PASS] Retrieve customer by ID.")

            # ---------------------------------
            # 5. Retrieve all customers
            # ---------------------------------

            customers = get_all_customers(db)

            assert any(
                item.id == customer.id
                for item in customers
            )

            print("[PASS] Customer listing.")

            # ---------------------------------
            # 6. Update customer details
            # ---------------------------------

            update_data = CustomerUpdate(
                area="Vellore",
                notes="Updated during internal testing",
            )

            updated_customer = update_customer(
                db,
                customer.id,
                update_data,
                owner.id,
            )

            assert updated_customer is not None
            assert updated_customer.area == "Vellore"
            assert updated_customer.notes == (
                "Updated during internal testing"
            )

            print("[PASS] Customer details update.")

            # ---------------------------------
            # 7. Change customer status
            # ---------------------------------

            status_data = CustomerStatusUpdate(
                status="BLOCKED"
            )

            blocked_customer = update_customer_status(
                db,
                customer.id,
                status_data,
                owner.id,
            )

            assert blocked_customer is not None
            assert blocked_customer.status == "BLOCKED"

            print("[PASS] Customer status change.")

            # ---------------------------------
            # 8. Verify audit records
            # ---------------------------------

            audit_records = list(
                db.scalars(
                    select(AuditLog).where(
                        AuditLog.record_id == customer.id
                    )
                ).all()
            )

            assert len(audit_records) == 3, (
                f"Expected 3 audit records, "
                f"found {len(audit_records)}"
            )

            actions = {
                record.action
                for record in audit_records
            }

            assert actions == {
                "CREATE",
                "UPDATE",
                "STATUS_CHANGE",
            }

            update_audit = next(
                record
                for record in audit_records
                if record.action == "UPDATE"
            )

            assert update_audit.old_values["area"] == "Chennai"
            assert update_audit.new_values["area"] == "Vellore"

            print("[PASS] Audit record creation.")
            print("[PASS] Audit old/new value verification.")

            print("\nALL CUSTOMER SERVICE TESTS PASSED.")

        finally:

            db.close()

            # Undo all test database changes.
            outer_transaction.rollback()

            print("\n[INFO] Test transaction rolled back.")

    # ---------------------------------
    # 9. Verify test data was removed
    # ---------------------------------

    if customer_id is not None:

        verification_db = SessionLocal()

        try:

            remaining_customer = verification_db.get(
                Customer,
                customer_id,
            )

            assert remaining_customer is None

            remaining_audits = verification_db.scalars(
                select(AuditLog).where(
                    AuditLog.record_id == customer_id
                )
            ).all()

            assert len(remaining_audits) == 0

            print("[PASS] No test customer remains.")
            print("[PASS] No test audit records remain.")

        finally:
            verification_db.close()

    print("\n====================================")
    print(" TEST EXECUTION COMPLETED")
    print("====================================")

def test_customer_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    customer_id = None

    print("\n====================================")
    print(" CUSTOMER API INTEGRATION TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None, "No active owner found."

            # Make API requests use our rollback-controlled DB session.
            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                # ---------------------------------
                # 1. Verify authentication protection
                # ---------------------------------

                response = client.get("/api/customers")

                assert response.status_code == 401, (
                    f"Expected 401, got {response.status_code}"
                )

                print("[PASS] Unauthenticated request rejected.")

                # Use the existing active owner for authorized API tests.
                # JWT authentication itself was tested in the Owner module.
                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # ---------------------------------
                # 2. Create customer
                # ---------------------------------

                mobile = (
                    "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
                )

                payload = {
                    "full_name": "API Test Customer",
                    "mobile_number": mobile,
                    "area": "Chennai",
                    "notes": "Temporary API test",
                }

                response = client.post(
                    "/api/customers",
                    json=payload,
                )

                assert response.status_code == 201, response.text

                customer_data = response.json()
                customer_id = customer_data["id"]

                assert customer_data["full_name"] == payload["full_name"]
                assert customer_data["status"] == "ACTIVE"

                print("[PASS] Customer creation API.")

                # ---------------------------------
                # 3. Duplicate mobile rejection
                # ---------------------------------

                response = client.post(
                    "/api/customers",
                    json=payload,
                )

                assert response.status_code == 409

                print("[PASS] Duplicate mobile API rejection.")

                # ---------------------------------
                # 4. Invalid input rejection
                # ---------------------------------

                invalid_payload = {
                    "full_name": "Invalid Customer",
                    "mobile_number": "abcdefghij",
                    "area": "Chennai",
                }

                response = client.post(
                    "/api/customers",
                    json=invalid_payload,
                )

                assert response.status_code == 422

                print("[PASS] Invalid mobile API validation.")

                # ---------------------------------
                # 5. List customers
                # ---------------------------------

                response = client.get("/api/customers")

                assert response.status_code == 200

                customers = response.json()

                assert any(
                    item["id"] == customer_id
                    for item in customers
                )

                print("[PASS] Customer listing API.")

                # ---------------------------------
                # 6. Retrieve customer by ID
                # ---------------------------------

                response = client.get(
                    f"/api/customers/{customer_id}"
                )

                assert response.status_code == 200
                assert response.json()["id"] == customer_id

                print("[PASS] Customer retrieval API.")

                # ---------------------------------
                # 7. Update customer
                # ---------------------------------

                response = client.patch(
                    f"/api/customers/{customer_id}",
                    json={
                        "area": "Vellore",
                        "notes": "Updated through API",
                    },
                )

                assert response.status_code == 200
                assert response.json()["area"] == "Vellore"

                print("[PASS] Customer update API.")

                # ---------------------------------
                # 8. Change customer status
                # ---------------------------------

                response = client.patch(
                    f"/api/customers/{customer_id}/status",
                    json={"status": "BLOCKED"},
                )

                assert response.status_code == 200
                assert response.json()["status"] == "BLOCKED"

                print("[PASS] Customer status API.")

                # ---------------------------------
                # 9. Non-existent customer
                # ---------------------------------

                response = client.get(
                    f"/api/customers/{uuid.uuid4()}"
                )

                assert response.status_code == 404

                print("[PASS] Non-existent customer returns 404.")

                # ---------------------------------
                # 10. Verify audit records
                # ---------------------------------

                audit_records = db.scalars(
                    select(AuditLog).where(
                        AuditLog.record_id == uuid.UUID(customer_id)
                    )
                ).all()

                assert len(audit_records) == 3

                print("[PASS] API operations create audit records.")

                print("\nALL CUSTOMER API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] API test transaction rolled back.")

    # Verify that no test data remains.
    if customer_id is not None:

        verification_db = SessionLocal()

        try:

            remaining_customer = verification_db.get(
                Customer,
                uuid.UUID(customer_id),
            )

            assert remaining_customer is None

            remaining_audits = verification_db.scalars(
                select(AuditLog).where(
                    AuditLog.record_id == uuid.UUID(customer_id)
                )
            ).all()

            assert len(remaining_audits) == 0

            print("[PASS] No API test customer remains.")
            print("[PASS] No API test audit records remain.")

        finally:
            verification_db.close()

    print("\n====================================")
    print(" API TEST EXECUTION COMPLETED")
    print("====================================")

# -----------------------------------------
# Helper: Initial loan payload
# -----------------------------------------

def make_initial_loan_payload():
    return {
        "principal_amount": 100000,
        "duration_days": 100,
        "interest_rate": 10,
        "disbursement_date": date.today().isoformat(),
        "disbursement_method": "CASH",
    }


# =========================================
# ACCOUNT SERVICE INTEGRATION TESTS
# =========================================

def test_account_service():

    customer_ids = []
    account_ids = []

    print("\n====================================")
    print(" ACCOUNT SERVICE INTEGRATION TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find an active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None, "No active owner found."

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customers
            # ---------------------------------

            def create_test_customer(name):

                mobile = (
                    "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
                )

                customer = create_customer(
                    db,
                    CustomerCreate(
                        full_name=name,
                        mobile_number=mobile,
                        area="Chennai",
                        notes="Temporary account test",
                    ),
                    owner.id,
                )

                customer_ids.append(customer.id)

                return customer

            customer_a = create_test_customer(
                "Account Test Customer A"
            )

            customer_b = create_test_customer(
                "Account Test Customer B"
            )

            customer_c = create_test_customer(
                "Account Test Customer C"
            )

            print("[PASS] Test customers created.")

            # ---------------------------------
            # Helper: Retrieve active LoanCycle
            # ---------------------------------

            def get_active_cycle(account_id):

                return db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account_id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

            # ---------------------------------
            # Helper: Fully repay and close account
            # ---------------------------------

            def permanently_close_account(account):

                cycle = get_active_cycle(account.id)

                assert cycle is not None

                batch = CollectionBatch(
                    customer_id=account.customer_id,
                    idempotency_key=uuid.uuid4(),
                    submitted_by=owner.id,
                )

                db.add(batch)
                db.flush()

                db.add(
                    CollectionTransaction(
                        batch_id=batch.id,
                        loan_cycle_id=cycle.id,
                        amount=Decimal(
                            str(cycle.principal_amount)
                        ),
                        payment_method="CASH",
                        collection_date=date.today(),
                        created_by=owner.id,
                    )
                )

                db.flush()

                verification = verify_account_closure(
                    db,
                    account.id,
                )

                assert verification["eligible_for_closure"] is True
                assert Decimal(
                    verification["outstanding_amount"]
                ) == Decimal("0.00")

                process_account_closure(
                    db=db,
                    account_id=account.id,
                    closure_type="COMPLETELY_CLOSED",
                    modified_by=owner.id,
                    notes="Account numbering reuse integration test",
                )

                db.refresh(account)
                db.refresh(cycle)

                assert account.status == "CLOSED"
                assert cycle.status == "CLOSED"

                return cycle

            # ---------------------------------
            # 3. First automatic account creation
            # ---------------------------------

            account_1 = create_account(
                db,
                AccountCreate(
                    customer_id=customer_a.id,
                    assignment_method="AUTO",
                    notes="First automatic account",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_ids.append(account_1.id)

            assert account_1.account_number == 1
            assert account_1.status == "ACTIVE"

            print("[PASS] First automatic account = 1.")

            # ---------------------------------
            # 4. Manual account creation
            # ---------------------------------

            account_15 = create_account(
                db,
                AccountCreate(
                    customer_id=customer_a.id,
                    assignment_method="MANUAL",
                    account_number=15,
                    notes="Manual account",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_ids.append(account_15.id)

            assert account_15.account_number == 15
            assert account_15.status == "ACTIVE"

            print("[PASS] Manual account creation = 15.")

            # ---------------------------------
            # 5. AUTO selects smallest available number
            # ---------------------------------

            account_2 = create_account(
                db,
                AccountCreate(
                    customer_id=customer_a.id,
                    assignment_method="AUTO",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_ids.append(account_2.id)

            assert account_2.account_number == 2

            print(
                "[PASS] AUTO selects smallest available number = 2."
            )

            # ---------------------------------
            # 6. Duplicate ACTIVE manual number rejection
            # ---------------------------------

            try:

                create_account(
                    db,
                    AccountCreate(
                        customer_id=customer_a.id,
                        assignment_method="MANUAL",
                        account_number=15,
                        initial_loan=make_initial_loan_payload(),
                    ),
                    owner.id,
                )

                raise AssertionError(
                    "Duplicate ACTIVE account number was accepted."
                )

            except ValueError as error:

                assert "already assigned to an active account" in str(error)

                print(
                    "[PASS] Duplicate ACTIVE manual account number rejected."
                )

            # ---------------------------------
            # 7. Same number allowed for another customer
            # ---------------------------------

            another_customer_account = create_account(
                db,
                AccountCreate(
                    customer_id=customer_b.id,
                    assignment_method="MANUAL",
                    account_number=1,
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_ids.append(another_customer_account.id)

            assert another_customer_account.account_number == 1
            assert another_customer_account.status == "ACTIVE"

            print(
                "[PASS] Same account number allowed for different customers."
            )

            # ---------------------------------
            # 8. Close account number 15
            # ---------------------------------

            old_account_15_id = account_15.id

            old_cycle_15 = permanently_close_account(
                account_15
            )

            assert account_15.status == "CLOSED"

            print(
                "[PASS] Account 15 permanently closed."
            )

            # ---------------------------------
            # 9. MANUAL reuse of CLOSED number 15
            # ---------------------------------

            reused_account_15 = create_account(
                db,
                AccountCreate(
                    customer_id=customer_a.id,
                    assignment_method="MANUAL",
                    account_number=15,
                    notes="Reused account number 15",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_ids.append(reused_account_15.id)

            assert reused_account_15.account_number == 15
            assert reused_account_15.status == "ACTIVE"

            assert reused_account_15.id != old_account_15_id

            # Historical Account must remain untouched.
            historical_account_15 = db.get(
                Account,
                old_account_15_id,
            )

            assert historical_account_15 is not None
            assert historical_account_15.status == "CLOSED"
            assert historical_account_15.account_number == 15

            # Historical LoanCycle must remain closed.
            historical_cycle_15 = db.get(
                LoanCycle,
                old_cycle_15.id,
            )

            assert historical_cycle_15 is not None
            assert historical_cycle_15.status == "CLOSED"

            print(
                "[PASS] MANUAL reuse of CLOSED account number 15."
            )

            print(
                "[PASS] Reused account has a new permanent UUID."
            )

            print(
                "[PASS] Historical Account and LoanCycle preserved."
            )

            # ---------------------------------
            # 10. Close account number 2
            # ---------------------------------

            old_account_2_id = account_2.id

            old_cycle_2 = permanently_close_account(
                account_2
            )

            assert account_2.status == "CLOSED"

            print(
                "[PASS] Account 2 permanently closed."
            )

            # ---------------------------------
            # 11. AUTO reuse of smallest available number
            # ---------------------------------

            reused_account_2 = create_account(
                db,
                AccountCreate(
                    customer_id=customer_a.id,
                    assignment_method="AUTO",
                    notes="Automatically reused account number 2",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_ids.append(reused_account_2.id)

            assert reused_account_2.account_number == 2
            assert reused_account_2.status == "ACTIVE"

            assert reused_account_2.id != old_account_2_id

            # Verify historical Account.
            historical_account_2 = db.get(
                Account,
                old_account_2_id,
            )

            assert historical_account_2 is not None
            assert historical_account_2.status == "CLOSED"
            assert historical_account_2.account_number == 2

            historical_cycle_2 = db.get(
                LoanCycle,
                old_cycle_2.id,
            )

            assert historical_cycle_2 is not None
            assert historical_cycle_2.status == "CLOSED"

            print(
                "[PASS] AUTO reuses smallest available number = 2."
            )

            print(
                "[PASS] AUTO reuse creates a new Account UUID."
            )

            print(
                "[PASS] Previous account number 2 history preserved."
            )

            # ---------------------------------
            # 12. More than 24 accounts
            # ---------------------------------

            customer_c_accounts = []

            for expected_number in range(1, 26):

                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer_c.id,
                        assignment_method="AUTO",
                        initial_loan=make_initial_loan_payload(),
                    ),
                    owner.id,
                )

                account_ids.append(account.id)
                customer_c_accounts.append(account)

                assert account.account_number == expected_number
                assert account.status == "ACTIVE"

            assert len(customer_c_accounts) == 25

            print(
                "[PASS] Customer can have more than 24 accounts."
            )

            # ---------------------------------
            # 13. Non-existent customer rejection
            # ---------------------------------

            try:

                create_account(
                    db,
                    AccountCreate(
                        customer_id=uuid.uuid4(),
                        assignment_method="AUTO",
                        initial_loan=make_initial_loan_payload(),
                    ),
                    owner.id,
                )

                raise AssertionError(
                    "Account creation for invalid customer was accepted."
                )

            except ValueError as error:

                assert "Customer not found" in str(error)

                print(
                    "[PASS] Non-existent customer rejected."
                )

            # ---------------------------------
            # 14. Verify initial LoanCycle creation
            # ---------------------------------

            initial_cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_1.id
                )
            )

            assert initial_cycle is not None
            assert initial_cycle.cycle_number == 1
            assert initial_cycle.status == "ACTIVE"

            assert initial_cycle.principal_amount == Decimal("100000.00")
            assert initial_cycle.duration_days == 100
            assert initial_cycle.interest_rate == 10

            assert initial_cycle.upfront_interest == Decimal("10000.00")
            assert initial_cycle.net_handover_amount == Decimal("90000.00")
            assert initial_cycle.daily_collection_amount == Decimal("1000.00")

            assert initial_cycle.disbursement_method == "CASH"

            print(
                "[PASS] Initial LoanCycle created correctly."
            )

            print(
                "[PASS] Principal, interest, handover and daily collection verified."
            )

            # ---------------------------------
            # 15. Verify every account has an initial LoanCycle
            # ---------------------------------

            all_initial_cycles = db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id.in_(account_ids)
                )
            ).all()

            assert len(all_initial_cycles) == len(account_ids)

            assert all(
                cycle.cycle_number == 1
                for cycle in all_initial_cycles
            )

            # Reused accounts should have active cycles.
            assert get_active_cycle(reused_account_15.id) is not None
            assert get_active_cycle(reused_account_2.id) is not None

            # Historical cycles must remain closed.
            assert get_active_cycle(account_15.id) is None
            assert get_active_cycle(account_2.id) is None

            print(
                "[PASS] Every Account has its own initial LoanCycle."
            )

            print(
                "[PASS] Reused Accounts have independent active LoanCycles."
            )

            print(
                "[PASS] Historical LoanCycles remain CLOSED."
            )

            # ---------------------------------
            # 16. Retrieve account by ID
            # ---------------------------------

            fetched_account = get_account_by_id(
                db,
                account_1.id,
            )

            assert fetched_account is not None
            assert fetched_account.id == account_1.id

            print(
                "[PASS] Retrieve account by ID."
            )

            # ---------------------------------
            # 17. Retrieve all accounts
            # ---------------------------------

            all_accounts = get_all_accounts(db)

            assert all(
                any(
                    item.id == account_id
                    for item in all_accounts
                )
                for account_id in account_ids
            )

            print(
                "[PASS] Retrieve all accounts."
            )

            # ---------------------------------
            # 18. Retrieve customer accounts
            # ---------------------------------

            customer_accounts = get_customer_accounts(
                db,
                customer_a.id,
            )

            active_customer_accounts = [
                account
                for account in customer_accounts
                if account.status == "ACTIVE"
            ]

            active_account_numbers = [
                account.account_number
                for account in active_customer_accounts
            ]

            assert active_account_numbers == [1, 2, 15]

            # Verify historical entries still exist.
            historical_accounts = [
                account
                for account in customer_accounts
                if account.status == "CLOSED"
            ]

            historical_account_numbers = [
                account.account_number
                for account in historical_accounts
            ]

            assert historical_account_numbers == [2, 15]

            print(
                "[PASS] Customer-wise account listing."
            )

            print(
                "[PASS] Active and historical account numbers verified."
            )

            # ---------------------------------
            # 19. Update account notes
            # ---------------------------------

            updated_account = update_account(
                db,
                account_1.id,
                AccountUpdate(
                    notes="Updated account notes"
                ),
                owner.id,
            )

            assert updated_account is not None
            assert updated_account.notes == "Updated account notes"

            print(
                "[PASS] Account notes update."
            )

            # ---------------------------------
            # 20. Verify account audit records
            # ---------------------------------

            account_audits = db.scalars(
                select(AuditLog).where(
                    AuditLog.record_id == account_1.id
                )
            ).all()

            assert len(account_audits) == 2

            actions = {
                record.action
                for record in account_audits
            }

            assert actions == {"CREATE", "UPDATE"}

            update_audit = next(
                record
                for record in account_audits
                if record.action == "UPDATE"
            )

            assert update_audit.old_values["notes"] == (
                "First automatic account"
            )

            assert update_audit.new_values["notes"] == (
                "Updated account notes"
            )

            print(
                "[PASS] Account audit records."
            )

            print(
                "[PASS] Audit old/new values verified."
            )

            # ---------------------------------
            # 21. Verify account creation audits
            # ---------------------------------

            creation_audits = db.scalars(
                select(AuditLog).where(
                    AuditLog.record_id.in_(account_ids),
                    AuditLog.action == "CREATE",
                )
            ).all()

            assert len(creation_audits) == len(account_ids)

            print(
                "[PASS] All account creation audits verified."
            )

            # ---------------------------------
            # 22. Verify closure history
            # ---------------------------------

            closure_records = db.scalars(
                select(Closure).where(
                    Closure.loan_cycle_id.in_([
                        old_cycle_15.id,
                        old_cycle_2.id,
                    ])
                )
            ).all()

            assert len(closure_records) == 2

            assert all(
                closure.closure_type == "COMPLETELY_CLOSED"
                for closure in closure_records
            )

            print(
                "[PASS] Permanent closure history preserved."
            )

            print(
                "\nALL ACCOUNT SERVICE TESTS PASSED."
            )

        finally:

            db.close()
            outer_transaction.rollback()

            print(
                "\n[INFO] Service test transaction rolled back."
            )

    # ---------------------------------
    # 23. Verify test data cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        for customer_id in customer_ids:

            assert verification_db.get(
                Customer,
                customer_id,
            ) is None

        remaining_cycles = verification_db.scalars(
            select(LoanCycle).where(
                LoanCycle.account_id.in_(account_ids)
            )
        ).all()

        remaining_audits = verification_db.scalars(
            select(AuditLog).where(
                AuditLog.record_id.in_(
                    account_ids + customer_ids
                )
            )
        ).all()

        remaining_closures = verification_db.scalars(
            select(Closure).where(
                Closure.loan_cycle_id.in_(
                    select(LoanCycle.id).where(
                        LoanCycle.account_id.in_(account_ids)
                    )
                )
            )
        ).all()

        remaining_batches = verification_db.scalars(
            select(CollectionBatch).where(
                CollectionBatch.customer_id.in_(customer_ids)
            )
        ).all()

        assert len(remaining_cycles) == 0
        assert len(remaining_audits) == 0
        assert len(remaining_closures) == 0
        assert len(remaining_batches) == 0

        print(
            "[PASS] No test accounts remain."
        )

        print(
            "[PASS] No test LoanCycles remain."
        )

        print(
            "[PASS] No test customers remain."
        )

        print(
            "[PASS] No test audit records remain."
        )

        print(
            "[PASS] No test closure records remain."
        )

        print(
            "[PASS] No test collection batches remain."
        )

    finally:

        verification_db.close()

    print("\n====================================")
    print(" ACCOUNT SERVICE TESTS COMPLETED")
    print("====================================")

# =========================================
# ACCOUNT API INTEGRATION TESTS
# =========================================

def test_account_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    from app.services.loan_cycle_service import process_account_closure

    from decimal import Decimal

    customer_id = None
    empty_customer_id = None

    account_ids = []
    batch_ids = []

    print("\n====================================")
    print(" ACCOUNT API INTEGRATION TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find an active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create a test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Account API Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary API test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create a customer without accounts
            # ---------------------------------

            empty_customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Account API Empty Customer",
                    mobile_number=(
                        "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                    notes="Temporary empty account test",
                ),
                owner.id,
            )

            empty_customer_id = empty_customer.id

            print("[PASS] Test customer without accounts created.")

            # ---------------------------------
            # 4. Helper: create API account
            # ---------------------------------

            def create_account_through_api(
                client,
                assignment_method,
                account_number=None,
                notes=None,
            ):

                payload = {
                    "customer_id": str(customer_id),
                    "assignment_method": assignment_method,
                    "initial_loan": make_initial_loan_payload(),
                }

                if account_number is not None:
                    payload["account_number"] = account_number

                if notes is not None:
                    payload["notes"] = notes

                response = client.post(
                    "/api/accounts",
                    json=payload,
                )

                assert response.status_code == 201, response.text

                account_data = response.json()

                account_ids.append(account_data["id"])

                return account_data

            # ---------------------------------
            # 5. Helper: completely close account
            # ---------------------------------

            def completely_close_account(account_id):

                parsed_id = uuid.UUID(account_id)

                account = db.get(Account, parsed_id)

                assert account is not None
                assert account.status == "ACTIVE"

                active_cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == parsed_id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert active_cycle is not None

                # ---------------------------------
                # Record full-principal collection
                # ---------------------------------

                batch = CollectionBatch(
                    customer_id=customer_id,
                    idempotency_key=uuid.uuid4(),
                    submitted_by=owner.id,
                )

                db.add(batch)
                db.flush()

                batch_ids.append(batch.id)

                transaction = CollectionTransaction(
                    batch_id=batch.id,
                    loan_cycle_id=active_cycle.id,
                    amount=Decimal("100000.00"),
                    payment_method="CASH",
                    collection_date=date.today(),
                    created_by=owner.id,
                )

                db.add(transaction)
                db.flush()

                # ---------------------------------
                # Verify closure eligibility
                # ---------------------------------

                verification = verify_account_closure(
                    db,
                    parsed_id,
                )

                assert verification["eligible_for_closure"] is True

                assert Decimal(
                    verification["outstanding_amount"]
                ) == Decimal("0.00")

                # ---------------------------------
                # Process owner-confirmed closure
                # ---------------------------------

                result = process_account_closure(
                    db=db,
                    account_id=parsed_id,
                    closure_type="COMPLETELY_CLOSED",
                    modified_by=owner.id,
                    notes="API integration test closure",
                )

                assert result["account_status"] == "CLOSED"

                db.refresh(account)
                db.refresh(active_cycle)

                assert account.status == "CLOSED"
                assert active_cycle.status == "CLOSED"

                print(
                    f"[PASS] Account {account.account_number} "
                    "completely closed."
                )

                return active_cycle.id

            # ---------------------------------
            # 6. Override API dependencies
            # ---------------------------------

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                # ---------------------------------
                # 7. Unauthenticated request
                # ---------------------------------

                response = client.get("/api/accounts")

                assert response.status_code == 401

                print("[PASS] Unauthenticated request rejected.")

                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # ---------------------------------
                # 8. First AUTO account
                # ---------------------------------

                account_1 = create_account_through_api(
                    client,
                    assignment_method="AUTO",
                    notes="First API account",
                )

                assert account_1["account_number"] == 1

                account_1_id = account_1["id"]

                print("[PASS] First AUTO account number = 1.")

                # ---------------------------------
                # 9. MANUAL account number 15
                # ---------------------------------

                account_15_old = create_account_through_api(
                    client,
                    assignment_method="MANUAL",
                    account_number=15,
                    notes="Original account 15",
                )

                assert account_15_old["account_number"] == 15

                account_15_old_id = account_15_old["id"]

                print("[PASS] MANUAL account number = 15.")

                # ---------------------------------
                # 10. AUTO selects smallest available
                # ---------------------------------

                account_2_old = create_account_through_api(
                    client,
                    assignment_method="AUTO",
                    notes="Second automatic account",
                )

                assert account_2_old["account_number"] == 2

                account_2_old_id = account_2_old["id"]

                print(
                    "[PASS] AUTO selects smallest available "
                    "number (2), not highest + 1."
                )

                # ---------------------------------
                # 11. Duplicate ACTIVE manual number
                # ---------------------------------

                response = client.post(
                    "/api/accounts",
                    json={
                        "customer_id": str(customer_id),
                        "assignment_method": "MANUAL",
                        "account_number": 15,
                        "initial_loan": make_initial_loan_payload(),
                    },
                )

                assert response.status_code == 409, response.text

                print(
                    "[PASS] Duplicate ACTIVE manual account "
                    "number returns 409."
                )

                # ---------------------------------
                # 12. Non-existent customer - account creation
                # ---------------------------------

                response = client.post(
                    "/api/accounts",
                    json={
                        "customer_id": str(uuid.uuid4()),
                        "assignment_method": "AUTO",
                        "initial_loan": make_initial_loan_payload(),
                    },
                )

                assert response.status_code == 404, response.text

                print("[PASS] Non-existent customer creation returns 404.")

                # ---------------------------------
                # 13. Invalid account number
                # ---------------------------------

                response = client.post(
                    "/api/accounts",
                    json={
                        "customer_id": str(customer_id),
                        "assignment_method": "MANUAL",
                        "account_number": 0,
                        "initial_loan": make_initial_loan_payload(),
                    },
                )

                assert response.status_code == 422, response.text

                print("[PASS] Invalid account number rejected.")

                # ---------------------------------
                # 14. Verify initial LoanCycles
                # ---------------------------------

                original_account_ids = [
                    uuid.UUID(account_1_id),
                    uuid.UUID(account_15_old_id),
                    uuid.UUID(account_2_old_id),
                ]

                original_cycles = db.scalars(
                    select(LoanCycle).where(
                        LoanCycle.account_id.in_(original_account_ids)
                    )
                ).all()

                assert len(original_cycles) == 3

                for cycle in original_cycles:

                    assert cycle.cycle_number == 1
                    assert cycle.status == "ACTIVE"

                    assert Decimal(
                        cycle.principal_amount
                    ) == Decimal("100000.00")

                    assert cycle.duration_days == 100
                    assert cycle.interest_rate == 10

                    assert Decimal(
                        cycle.upfront_interest
                    ) == Decimal("10000.00")

                    assert Decimal(
                        cycle.net_handover_amount
                    ) == Decimal("90000.00")

                    assert Decimal(
                        cycle.daily_collection_amount
                    ) == Decimal("1000.00")

                print("[PASS] Initial LoanCycles created through API.")
                print("[PASS] Principal, interest and handover verified.")
                print("[PASS] Daily collection calculation verified.")

                # ---------------------------------
                # 15. Close original account 15
                # ---------------------------------

                old_15_cycle_id = completely_close_account(
                    account_15_old_id
                )

                # ---------------------------------
                # 16. MANUAL reuse of CLOSED number
                # ---------------------------------

                account_15_new = create_account_through_api(
                    client,
                    assignment_method="MANUAL",
                    account_number=15,
                    notes="New account reusing closed number 15",
                )

                account_15_new_id = account_15_new["id"]

                assert account_15_new["account_number"] == 15

                assert account_15_new_id != account_15_old_id

                print(
                    "[PASS] MANUAL reuse of CLOSED account number "
                    "creates a new Account."
                )

                # ---------------------------------
                # 17. Verify old account remains historical
                # ---------------------------------

                old_15_account = db.get(
                    Account,
                    uuid.UUID(account_15_old_id),
                )

                new_15_account = db.get(
                    Account,
                    uuid.UUID(account_15_new_id),
                )

                assert old_15_account is not None
                assert new_15_account is not None

                assert old_15_account.id != new_15_account.id

                assert old_15_account.account_number == 15
                assert new_15_account.account_number == 15

                assert old_15_account.status == "CLOSED"
                assert new_15_account.status == "ACTIVE"

                old_15_cycle = db.get(
                    LoanCycle,
                    old_15_cycle_id,
                )

                assert old_15_cycle.status == "CLOSED"

                new_15_cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == new_15_account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert new_15_cycle is not None
                assert new_15_cycle.cycle_number == 1

                print(
                    "[PASS] Historical account and LoanCycle "
                    "remain unchanged."
                )

                # ---------------------------------
                # 18. Close original account 2
                # ---------------------------------

                old_2_cycle_id = completely_close_account(
                    account_2_old_id
                )

                # ---------------------------------
                # 19. AUTO reuse of CLOSED number
                # ---------------------------------

                account_2_new = create_account_through_api(
                    client,
                    assignment_method="AUTO",
                    notes="New account reusing closed number 2",
                )

                account_2_new_id = account_2_new["id"]

                assert account_2_new["account_number"] == 2

                assert account_2_new_id != account_2_old_id

                print(
                    "[PASS] AUTO reuses the smallest available "
                    "CLOSED account number."
                )

                # ---------------------------------
                # 20. Verify old and new account 2
                # ---------------------------------

                old_2_account = db.get(
                    Account,
                    uuid.UUID(account_2_old_id),
                )

                new_2_account = db.get(
                    Account,
                    uuid.UUID(account_2_new_id),
                )

                assert old_2_account.status == "CLOSED"
                assert new_2_account.status == "ACTIVE"

                assert old_2_account.id != new_2_account.id

                assert old_2_account.account_number == 2
                assert new_2_account.account_number == 2

                old_2_cycle = db.get(
                    LoanCycle,
                    old_2_cycle_id,
                )

                assert old_2_cycle.status == "CLOSED"

                print(
                    "[PASS] Reused account number has a new UUID "
                    "and independent LoanCycle."
                )

                # ---------------------------------
                # 21. Verify all initial LoanCycles
                # ---------------------------------

                all_test_account_ids = [
                    uuid.UUID(account_id)
                    for account_id in account_ids
                ]

                all_cycles = db.scalars(
                    select(LoanCycle).where(
                        LoanCycle.account_id.in_(
                            all_test_account_ids
                        )
                    )
                ).all()

                assert len(all_cycles) == 5

                for account_id in all_test_account_ids:

                    account_cycles = [
                        cycle
                        for cycle in all_cycles
                        if cycle.account_id == account_id
                    ]

                    assert len(account_cycles) == 1
                    assert account_cycles[0].cycle_number == 1

                print("[PASS] Every Account has its own initial LoanCycle.")

                # ---------------------------------
                # 22. Verify active and closed states
                # ---------------------------------

                assert db.get(
                    Account,
                    uuid.UUID(account_1_id),
                ).status == "ACTIVE"

                assert db.get(
                    Account,
                    uuid.UUID(account_15_old_id),
                ).status == "CLOSED"

                assert db.get(
                    Account,
                    uuid.UUID(account_15_new_id),
                ).status == "ACTIVE"

                assert db.get(
                    Account,
                    uuid.UUID(account_2_old_id),
                ).status == "CLOSED"

                assert db.get(
                    Account,
                    uuid.UUID(account_2_new_id),
                ).status == "ACTIVE"

                print("[PASS] Account status transitions verified.")

                # ---------------------------------
                # 23. List all accounts
                # ---------------------------------

                response = client.get("/api/accounts")

                assert response.status_code == 200, response.text

                all_accounts = response.json()

                returned_ids = {
                    item["id"]
                    for item in all_accounts
                }

                assert set(account_ids).issubset(returned_ids)

                print("[PASS] All accounts listing API.")

                # ---------------------------------
                # 24. Customer-wise account listing
                # ---------------------------------

                response = client.get(
                    f"/api/accounts/customer/{customer_id}"
                )

                assert response.status_code == 200, response.text

                customer_accounts = response.json()

                returned_customer_ids = {
                    item["id"]
                    for item in customer_accounts
                }

                assert set(account_ids).issubset(
                    returned_customer_ids
                )

                # Both historical and new accounts must be retained.
                account_number_15_records = [
                    item
                    for item in customer_accounts
                    if item["account_number"] == 15
                ]

                account_number_2_records = [
                    item
                    for item in customer_accounts
                    if item["account_number"] == 2
                ]

                assert len(account_number_15_records) == 2
                assert len(account_number_2_records) == 2

                print(
                    "[PASS] Customer account listing preserves "
                    "historical and active accounts."
                )

                # ---------------------------------
                # 25. Existing customer without accounts
                # ---------------------------------

                response = client.get(
                    f"/api/accounts/customer/{empty_customer_id}"
                )

                assert response.status_code == 200, response.text

                assert response.json() == [], (
                    f"Expected empty account list, got: {response.json()}"
                )

                print(
                    "[PASS] Existing customer without accounts "
                    "returns 200 and []."
                )

                # ---------------------------------
                # 26. Non-existent customer account listing
                # ---------------------------------

                nonexistent_customer_id = uuid.uuid4()

                response = client.get(
                    f"/api/accounts/customer/{nonexistent_customer_id}"
                )

                assert response.status_code == 404, response.text

                assert response.json() == {
                    "detail": "Customer not found."
                }, (
                    f"Unexpected error response: {response.json()}"
                )

                print(
                    "[PASS] Non-existent customer account listing "
                    "returns 404."
                )

                # ---------------------------------
                # 27. Retrieve account by ID
                # ---------------------------------

                response = client.get(
                    f"/api/accounts/{account_1_id}"
                )

                assert response.status_code == 200, response.text

                account_response = response.json()

                account_data = account_response["account"]

                assert account_data["id"] == account_1_id
                assert account_data["account_number"] == 1
                assert account_data["customer_id"] == str(customer_id)
                assert account_data["status"] == "ACTIVE"

                assert account_response["customer"]["id"] == str(customer_id)
                assert account_response["current_loan_cycle"]["cycle_number"] == 1

                print("[PASS] Individual account details API.")

                # ---------------------------------
                # 28. Retrieve historical account by ID
                # ---------------------------------

                response = client.get(
                    f"/api/accounts/{account_15_old_id}"
                )

                assert response.status_code == 200, response.text

                historical_response = response.json()

                assert historical_response["account"]["id"] == account_15_old_id
                assert historical_response["account"]["account_number"] == 15

                print("[PASS] Historical account remains retrievable.")

                # ---------------------------------
                # 29. Update account notes
                # ---------------------------------

                response = client.patch(
                    f"/api/accounts/{account_1_id}",
                    json={
                        "notes": "Updated through account API",
                    },
                )

                assert response.status_code == 200, response.text

                assert response.json()["notes"] == (
                    "Updated through account API"
                )

                print("[PASS] Account notes update API.")

                # ---------------------------------
                # 30. Empty update validation
                # ---------------------------------

                response = client.patch(
                    f"/api/accounts/{account_1_id}",
                    json={},
                )

                assert response.status_code == 422, response.text

                print("[PASS] Empty account update rejected.")

                # ---------------------------------
                # 31. Non-existent account
                # ---------------------------------

                response = client.get(
                    f"/api/accounts/{uuid.uuid4()}"
                )

                assert response.status_code == 404

                print("[PASS] Non-existent account returns 404.")

                # ---------------------------------
                # 32. Verify financial summary
                # ---------------------------------

                account_1_cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == uuid.UUID(account_1_id),
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert account_1_cycle is not None

                total_collected = db.scalar(
                    select(
                        func.coalesce(
                            func.sum(CollectionTransaction.amount),
                            0,
                        )
                    ).where(
                        CollectionTransaction.loan_cycle_id
                        == account_1_cycle.id
                    )
                )

                outstanding = (
                    Decimal(account_1_cycle.principal_amount)
                    - Decimal(total_collected)
                )

                assert Decimal(total_collected) == Decimal("0.00")
                assert outstanding == Decimal("100000.00")

                print("[PASS] Initial outstanding principal verified.")

                # ---------------------------------
                # 33. Verify audit records
                # ---------------------------------

                parsed_account_ids = [
                    uuid.UUID(account_id)
                    for account_id in account_ids
                ]

                audit_records = db.scalars(
                    select(AuditLog).where(
                        AuditLog.record_id.in_(parsed_account_ids)
                    )
                ).all()

                actions = [
                    record.action
                    for record in audit_records
                ]

                assert actions.count("CREATE") == 5
                assert actions.count("UPDATE") == 1

                assert actions.count(
                    "ACCOUNT_COMPLETELY_CLOSED"
                ) == 2

                print("[PASS] Account creation audit records verified.")
                print("[PASS] Account update audit record verified.")
                print("[PASS] Account closure audit records verified.")

                # ---------------------------------
                # 34. Verify closure records
                # ---------------------------------

                closure_records = db.scalars(
                    select(Closure).where(
                        Closure.loan_cycle_id.in_(
                            [old_15_cycle_id, old_2_cycle_id]
                        )
                    )
                ).all()

                assert len(closure_records) == 2

                assert all(
                    closure.closure_type == "COMPLETELY_CLOSED"
                    for closure in closure_records
                )

                print("[PASS] Complete closure records verified.")

                print("\nALL ACCOUNT API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] API test transaction rolled back.")

    # ---------------------------------
    # 35. Verify test data cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        parsed_account_ids = [
            uuid.UUID(account_id)
            for account_id in account_ids
        ]

        remaining_accounts = verification_db.scalars(
            select(Account).where(
                Account.id.in_(parsed_account_ids)
            )
        ).all()

        remaining_cycles = verification_db.scalars(
            select(LoanCycle).where(
                LoanCycle.account_id.in_(parsed_account_ids)
            )
        ).all()

        remaining_audits = verification_db.scalars(
            select(AuditLog).where(
                AuditLog.record_id.in_(
                    parsed_account_ids + [
                        customer_id,
                        empty_customer_id,
                    ]
                )
            )
        ).all()

        remaining_closures = verification_db.scalars(
            select(Closure).where(
                Closure.loan_cycle_id.in_(
                    select(LoanCycle.id).where(
                        LoanCycle.account_id.in_(parsed_account_ids)
                    )
                )
            )
        ).all()

        remaining_batches = verification_db.scalars(
            select(CollectionBatch).where(
                CollectionBatch.id.in_(batch_ids)
            )
        ).all()

        assert len(remaining_accounts) == 0
        assert len(remaining_cycles) == 0
        assert len(remaining_audits) == 0
        assert len(remaining_closures) == 0
        assert len(remaining_batches) == 0

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        assert verification_db.get(
            Customer,
            empty_customer_id,
        ) is None

        print("[PASS] No API test accounts remain.")
        print("[PASS] No API test LoanCycles remain.")
        print("[PASS] No API test audit records remain.")
        print("[PASS] No API test closure records remain.")
        print("[PASS] No API test collection batches remain.")
        print("[PASS] No API test customer remains.")
        print("[PASS] No API test customer without accounts remains.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" ACCOUNT API TESTS COMPLETED")
    print("====================================")

def test_account_concurrency():

    customer_id = None
    account_ids = []
    account_numbers = []
    existing_account_ids = []
    existing_cycle_ids = []

    print("\n====================================")
    print(" ACCOUNT CONCURRENCY INTEGRATION TEST")
    print("====================================\n")

    try:

        # ---------------------------------
        # 1. Create a committed test customer
        # ---------------------------------

        setup_db = SessionLocal()

        try:

            owner = setup_db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None, "No active owner found."

            owner_id = owner.id

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                setup_db,
                CustomerCreate(
                    full_name="Concurrency Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary concurrency test",
                ),
                owner_id,
            )

            customer_id = customer.id

            print("[PASS] Committed test customer created.")

        finally:
            setup_db.close()

        # ---------------------------------
        # 2. Prepare simultaneous requests
        # ---------------------------------

        barrier = Barrier(2)

        def create_account_concurrently():

            worker_db = SessionLocal()

            try:

                barrier.wait(timeout=15)

                account = create_account(
                    worker_db,
                    AccountCreate(
                        customer_id=customer_id,
                        assignment_method="AUTO",
                        initial_loan=make_initial_loan_payload(),
                    ),
                    owner_id,
                )

                return {
                    "account_id": account.id,
                    "account_number": account.account_number,
                    "customer_id": account.customer_id,
                    "status": account.status,
                }

            finally:
                worker_db.close()

        # ---------------------------------
        # 3. Execute two independent sessions
        # ---------------------------------

        with ThreadPoolExecutor(max_workers=2) as executor:

            futures = [
                executor.submit(create_account_concurrently)
                for _ in range(2)
            ]

            results = [
                future.result(timeout=30)
                for future in futures
            ]

        account_ids = [
            result["account_id"]
            for result in results
        ]

        account_numbers = [
            result["account_number"]
            for result in results
        ]

        print("[PASS] Both concurrent requests completed.")

        # ---------------------------------
        # 4. Verify account numbering
        # ---------------------------------

        assert len(account_ids) == 2
        assert len(set(account_ids)) == 2

        assert sorted(account_numbers) == [1, 2], (
            f"Expected account numbers [1, 2], "
            f"received {sorted(account_numbers)}"
        )

        assert len(set(account_numbers)) == 2, (
            "Duplicate account numbers were generated."
        )

        for result in results:

            assert result["customer_id"] == customer_id
            assert result["status"] == "ACTIVE"

        print("[PASS] Both accounts received unique UUIDs.")
        print("[PASS] Concurrent AUTO numbering = 1 and 2.")
        print("[PASS] Both accounts are ACTIVE.")

        # ---------------------------------
        # 5. Verify concurrent LoanCycles
        # ---------------------------------

        verification_db = SessionLocal()

        try:

            concurrent_accounts = verification_db.scalars(
                select(Account).where(
                    Account.id.in_(account_ids)
                )
            ).all()

            assert len(concurrent_accounts) == 2

            concurrent_cycles = verification_db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id.in_(account_ids)
                )
            ).all()

            assert len(concurrent_cycles) == 2

            for account in concurrent_accounts:

                account_cycles = [
                    cycle
                    for cycle in concurrent_cycles
                    if cycle.account_id == account.id
                ]

                assert len(account_cycles) == 1

                cycle = account_cycles[0]

                assert cycle.cycle_number == 1
                assert cycle.status == "ACTIVE"

                assert Decimal(
                    cycle.principal_amount
                ) == Decimal("100000.00")

                assert cycle.duration_days == 100
                assert cycle.interest_rate == 10

                assert Decimal(
                    cycle.upfront_interest
                ) == Decimal("10000.00")

                assert Decimal(
                    cycle.net_handover_amount
                ) == Decimal("90000.00")

                assert Decimal(
                    cycle.daily_collection_amount
                ) == Decimal("1000.00")

            print("[PASS] Both accounts have independent initial LoanCycles.")
            print("[PASS] LoanCycle financial calculations verified.")

        finally:
            verification_db.close()

        # ---------------------------------
        # 6. Verify next AUTO allocation
        # ---------------------------------

        sequential_db = SessionLocal()

        try:

            next_account = create_account(
                sequential_db,
                AccountCreate(
                    customer_id=customer_id,
                    assignment_method="AUTO",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner_id,
            )

            account_ids.append(next_account.id)

            assert next_account.account_number == 3

            assert next_account.status == "ACTIVE"

            print(
                "[PASS] Next AUTO account receives number 3 "
                "after concurrent creation."
            )

        finally:
            sequential_db.close()

        # ---------------------------------
        # 7. Verify final active numbering
        # ---------------------------------

        verification_db = SessionLocal()

        try:

            final_accounts = verification_db.scalars(
                select(Account).where(
                    Account.customer_id == customer_id,
                    Account.status == "ACTIVE",
                )
            ).all()

            final_numbers = sorted(
                account.account_number
                for account in final_accounts
            )

            assert final_numbers == [1, 2, 3]

            assert len(final_numbers) == len(set(final_numbers))

            assert len(final_accounts) == 3

            final_cycles = verification_db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id.in_(account_ids),
                    LoanCycle.status == "ACTIVE",
                )
            ).all()

            assert len(final_cycles) == 3

            print("[PASS] Final active account numbers = 1, 2, 3.")
            print("[PASS] No duplicate active account numbers.")
            print("[PASS] All three accounts have ACTIVE LoanCycles.")

        finally:
            verification_db.close()

        print("\nALL ACCOUNT CONCURRENCY TESTS PASSED.")

    finally:

        # ---------------------------------
        # 8. Clean up committed test records
        # ---------------------------------

        if customer_id is not None:

            cleanup_db = SessionLocal()

            try:

                existing_account_ids = list(
                    cleanup_db.scalars(
                        select(Account.id).where(
                            Account.customer_id == customer_id
                        )
                    ).all()
                )

                existing_cycle_ids = list(
                    cleanup_db.scalars(
                        select(LoanCycle.id).where(
                            LoanCycle.account_id.in_(
                                existing_account_ids
                            )
                        )
                    ).all()
                )

                record_ids = (
                    existing_account_ids
                    + existing_cycle_ids
                    + [customer_id]
                )

                # Delete audit records first.
                cleanup_db.execute(
                    delete(AuditLog).where(
                        AuditLog.record_id.in_(record_ids)
                    )
                )

                # Delete LoanCycles before parent Accounts.
                cleanup_db.execute(
                    delete(LoanCycle).where(
                        LoanCycle.account_id.in_(
                            existing_account_ids
                        )
                    )
                )

                cleanup_db.execute(
                    delete(Account).where(
                        Account.customer_id == customer_id
                    )
                )

                cleanup_db.execute(
                    delete(Customer).where(
                        Customer.id == customer_id
                    )
                )

                cleanup_db.commit()

                print("\n[INFO] Concurrency test records cleaned up.")

            except Exception:
                cleanup_db.rollback()
                raise

            finally:
                cleanup_db.close()

            # ---------------------------------
            # 9. Verify cleanup
            # ---------------------------------

            verification_db = SessionLocal()

            try:

                remaining_customer = verification_db.get(
                    Customer,
                    customer_id,
                )

                remaining_accounts = verification_db.scalars(
                    select(Account).where(
                        Account.customer_id == customer_id
                    )
                ).all()

                remaining_cycles = verification_db.scalars(
                    select(LoanCycle).where(
                        LoanCycle.account_id.in_(
                            existing_account_ids
                        )
                    )
                ).all()

                remaining_audits = verification_db.scalars(
                    select(AuditLog).where(
                        AuditLog.record_id.in_(
                            existing_account_ids
                            + existing_cycle_ids
                            + [customer_id]
                        )
                    )
                ).all()

                assert remaining_customer is None
                assert len(remaining_accounts) == 0
                assert len(remaining_cycles) == 0
                assert len(remaining_audits) == 0

                print("[PASS] No concurrency test customer remains.")
                print("[PASS] No concurrency test accounts remain.")
                print("[PASS] No concurrency test LoanCycles remain.")
                print("[PASS] No concurrency test audit records remain.")

            finally:
                verification_db.close()

    print("\n====================================")
    print(" CONCURRENCY TEST COMPLETED")
    print("====================================")
# =========================================
# ACCOUNT DETAILS SERVICE INTEGRATION TEST
# =========================================

def test_account_details_service():

    from app.services.loan_cycle_service import (
        verify_account_closure,
        process_account_closure,
    )

    from app.schemas.loan_cycle import LoanCycleRenewalCreate

    from datetime import timedelta

    customer_id = None
    account_ids = []
    batch_ids = []

    print("\n====================================")
    print(" ACCOUNT DETAILS SERVICE TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find an active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Account Details Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary Account Details test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create collection batch
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            batch_ids.append(batch.id)

            print("[PASS] Collection batch created.")

            # ---------------------------------
            # 4. Create Account with backdated
            #    initial disbursement
            # ---------------------------------

            initial_loan = make_initial_loan_payload()

            initial_loan["disbursement_date"] = (
                date.today() - timedelta(days=10)
            ).isoformat()

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=initial_loan,
                ),
                owner.id,
            )

            account_ids.append(account.id)

            first_cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id
                )
            )

            assert first_cycle is not None

            assert first_cycle.cycle_number == 1
            assert first_cycle.status == "ACTIVE"

            assert first_cycle.disbursement_date == (
                date.today() - timedelta(days=10)
            )

            print("[PASS] Account and initial LoanCycle created.")
            print("[PASS] Backdated disbursement date verified.")

            # ---------------------------------
            # 5. Fully repay the first cycle
            # ---------------------------------

            db.add(
                CollectionTransaction(
                    batch_id=batch.id,
                    loan_cycle_id=first_cycle.id,
                    amount=Decimal("100000.00"),
                    payment_method="CASH",
                    collection_date=(
                        date.today() - timedelta(days=4)
                    ),
                    created_by=owner.id,
                )
            )

            db.flush()

            verification = verify_account_closure(
                db,
                account.id,
            )

            assert verification["eligible_for_closure"] is True

            assert Decimal(
                verification["total_collected"]
            ) == Decimal("100000.00")

            assert Decimal(
                verification["outstanding_amount"]
            ) == Decimal("0.00")

            print("[PASS] First LoanCycle fully repaid.")
            print("[PASS] Zero outstanding balance verified.")

            # ---------------------------------
            # 6. Perform genuine renewal
            # ---------------------------------

            renewal_data = LoanCycleRenewalCreate(
                disbursement_date=(
                    date.today() - timedelta(days=3)
                ),
                disbursement_method="CASH",
            )

            renewal_result = process_account_closure(
                db=db,
                account_id=account.id,
                closure_type="RENEWED",
                modified_by=owner.id,
                notes="Account Details test renewal",
                renewal_data=renewal_data,
            )

            assert renewal_result["account_status"] == "ACTIVE"
            assert renewal_result["closure_type"] == "RENEWED"

            db.refresh(account)
            db.refresh(first_cycle)

            assert account.status == "ACTIVE"
            assert first_cycle.status == "CLOSED"

            print("[PASS] Genuine account renewal processed.")
            print("[PASS] Account remains ACTIVE.")
            print("[PASS] Previous LoanCycle closed.")

            # ---------------------------------
            # 7. Verify second LoanCycle
            # ---------------------------------

            second_cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.cycle_number == 2,
                )
            )

            assert second_cycle is not None

            assert second_cycle.status == "ACTIVE"

            assert second_cycle.disbursement_date == (
                date.today() - timedelta(days=3)
            )

            assert second_cycle.principal_amount == Decimal(
                "100000.00"
            )

            assert second_cycle.duration_days == 100
            assert second_cycle.interest_rate == 10

            assert second_cycle.upfront_interest == Decimal(
                "10000.00"
            )

            assert second_cycle.net_handover_amount == Decimal(
                "90000.00"
            )

            assert second_cycle.daily_collection_amount == Decimal(
                "1000.00"
            )

            print("[PASS] Second LoanCycle created.")
            print("[PASS] Previous loan terms inherited.")
            print("[PASS] Renewal disbursement date verified.")

            # ---------------------------------
            # 8. Create collections for cycle 2
            # ---------------------------------

            db.add_all([
                CollectionTransaction(
                    batch_id=batch.id,
                    loan_cycle_id=second_cycle.id,
                    amount=Decimal("2000.00"),
                    payment_method="CASH",
                    collection_date=date.today(),
                    created_by=owner.id,
                ),
                CollectionTransaction(
                    batch_id=batch.id,
                    loan_cycle_id=second_cycle.id,
                    amount=Decimal("1000.00"),
                    payment_method="UPI",
                    collection_date=date.today(),
                    created_by=owner.id,
                ),
            ])

            db.flush()

            print("[PASS] Multiple collection transactions created.")
            print("[PASS] CASH and UPI transactions recorded.")

            # ---------------------------------
            # 9. Verify Account Details retrieval
            # ---------------------------------

            details = get_account_details(
                db,
                account.id,
            )

            assert details is not None

            assert details.account.id == account.id
            assert details.account.account_number == 1
            assert details.account.status == "ACTIVE"

            print("[PASS] Account Details retrieved.")

            # ---------------------------------
            # 10. Verify customer information
            # ---------------------------------

            assert details.customer.id == customer.id

            assert (
                details.customer.full_name
                == "Account Details Test Customer"
            )

            assert details.customer.mobile_number == mobile
            assert details.customer.area == "Chennai"

            print("[PASS] Customer information verified.")

            # ---------------------------------
            # 11. Verify current LoanCycle
            # ---------------------------------

            assert details.current_loan_cycle is not None

            assert details.current_loan_cycle.id == second_cycle.id

            assert details.current_loan_cycle.cycle_number == 2

            assert details.current_loan_cycle.status == "ACTIVE"

            print("[PASS] Current LoanCycle retrieved.")

            # ---------------------------------
            # 12. Verify complete LoanCycle history
            # ---------------------------------

            assert len(details.loan_cycle_history) == 2

            history_cycles = [
                item.loan_cycle.cycle_number
                for item in details.loan_cycle_history
            ]

            assert history_cycles == [1, 2]

            first_history_item = details.loan_cycle_history[0]

            assert first_history_item.loan_cycle.id == first_cycle.id

            assert first_history_item.closure is not None

            assert (
                first_history_item.closure.closure_type
                == "RENEWED"
            )

            assert (
                first_history_item.closure.closure_date
                == date.today()
            )

            assert (
                first_history_item.closure.notes
                == "Account Details test renewal"
            )

            second_history_item = details.loan_cycle_history[1]

            assert second_history_item.loan_cycle.id == second_cycle.id

            assert second_history_item.closure is None

            print("[PASS] Complete LoanCycle history retrieved.")
            print("[PASS] Previous cycle closure information verified.")
            print("[PASS] Current cycle has no closure record.")

            # ---------------------------------
            # 13. Verify financial summary
            # ---------------------------------

            summary = details.financial_summary

            assert summary is not None

            assert (
                summary.principal_amount
                == Decimal("100000.00")
            )

            assert (
                summary.daily_collection_amount
                == Decimal("1000.00")
            )

            assert (
                summary.total_collected
                == Decimal("3000.00")
            )

            assert (
                summary.outstanding_principal
                == Decimal("97000.00")
            )

            assert summary.duration_days == 100

            assert summary.days_beyond_duration == 0
            assert summary.total_leave_days == 0
            assert summary.actual_completion_date is None
            assert summary.actual_repayment_duration_days is None

            print("[PASS] Current cycle principal verified.")
            print("[PASS] Daily collection verified.")
            print("[PASS] Total collection calculation verified.")
            print("[PASS] Outstanding principal calculation verified.")

            print("[PASS] Days beyond duration calculation verified.")
            print("[PASS] Historical leave-day count verified.")
            print("[PASS] Incomplete loan completion date verified.")
            print("[PASS] Incomplete loan repayment duration verified.")
            # ---------------------------------
            # 14. Verify repayment progress
            # ---------------------------------

            # Disbursement was 3 days ago.
            # Actual remaining days = 100 - 3 = 97.
            #
            # Outstanding = 97,000
            # Daily collection = 1,000
            # Amount-wise remaining days = 97.
            #
            # Difference = 97 - 97 = 0.
            # Status = ON_TRACK.

            assert summary.actual_remaining_days == 97

            assert (
                summary.amount_wise_remaining_days
                == Decimal("97.00")
            )

            assert (
                summary.progress_difference_days
                == Decimal("0.00")
            )

            assert summary.progress_status == "ON_TRACK"

            print("[PASS] Calendar days elapsed verified.")
            print("[PASS] Disbursement day exclusion verified.")
            print("[PASS] Amount-wise remaining days verified.")
            print("[PASS] Progress difference verified.")
            print("[PASS] ON_TRACK classification verified.")

            # ---------------------------------
            # 15. Non-existent account
            # ---------------------------------

            missing_details = get_account_details(
                db,
                uuid.uuid4(),
            )

            assert missing_details is None

            print("[PASS] Non-existent account returns None.")

            # ---------------------------------
            # 16. Create second Account
            # ---------------------------------

            second_account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_ids.append(second_account.id)

            assert second_account.account_number == 2

            second_account_cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == second_account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert second_account_cycle is not None

            print("[PASS] Second test Account created.")

            # ---------------------------------
            # 17. Fully repay second Account
            # ---------------------------------

            db.add(
                CollectionTransaction(
                    batch_id=batch.id,
                    loan_cycle_id=second_account_cycle.id,
                    amount=Decimal("100000.00"),
                    payment_method="CASH",
                    collection_date=date.today(),
                    created_by=owner.id,
                )
            )

            db.flush()

            second_verification = verify_account_closure(
                db,
                second_account.id,
            )

            assert second_verification["eligible_for_closure"] is True

            assert Decimal(
                second_verification["outstanding_amount"]
            ) == Decimal("0.00")

            print("[PASS] Second Account fully repaid.")

            # ---------------------------------
            # 18. Completely close second Account
            # ---------------------------------

            closure_result = process_account_closure(
                db=db,
                account_id=second_account.id,
                closure_type="COMPLETELY_CLOSED",
                modified_by=owner.id,
                notes="Account Details permanent closure test",
            )

            assert closure_result["account_status"] == "CLOSED"

            db.refresh(second_account)
            db.refresh(second_account_cycle)

            assert second_account.status == "CLOSED"
            assert second_account_cycle.status == "CLOSED"

            print("[PASS] Second Account completely closed.")
            print("[PASS] Closed Account has no ACTIVE LoanCycle.")

            # ---------------------------------
            # 19. Verify details for closed Account
            # ---------------------------------

            closed_details = get_account_details(
                db,
                second_account.id,
            )

            assert closed_details is not None

            assert closed_details.account.status == "CLOSED"

            assert closed_details.current_loan_cycle is None

            assert closed_details.financial_summary is None

            assert len(closed_details.loan_cycle_history) == 1

            assert (
                closed_details.loan_cycle_history[0].closure
                is not None
            )

            assert (
                closed_details.loan_cycle_history[0]
                .closure.closure_type
                == "COMPLETELY_CLOSED"
            )

            print("[PASS] Completely closed Account details retrieved.")
            print("[PASS] Closed Account has no financial summary.")
            print("[PASS] Closed Account history preserved.")

            print("\nALL ACCOUNT DETAILS SERVICE TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print(
                "\n[INFO] Account Details test transaction rolled back."
            )

    # ---------------------------------
    # 20. Verify test data cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        remaining_cycles = verification_db.scalars(
            select(LoanCycle).where(
                LoanCycle.account_id.in_(account_ids)
            )
        ).all()

        remaining_closures = verification_db.scalars(
            select(Closure).where(
                Closure.loan_cycle_id.in_(
                    select(LoanCycle.id).where(
                        LoanCycle.account_id.in_(account_ids)
                    )
                )
            )
        ).all()

        remaining_transactions = verification_db.scalars(
            select(CollectionTransaction).where(
                CollectionTransaction.batch_id.in_(batch_ids)
            )
        ).all()

        remaining_batches = verification_db.scalars(
            select(CollectionBatch).where(
                CollectionBatch.id.in_(batch_ids)
            )
        ).all()

        assert len(remaining_cycles) == 0
        assert len(remaining_closures) == 0
        assert len(remaining_transactions) == 0
        assert len(remaining_batches) == 0

        print("[PASS] No Account Details test accounts remain.")
        print("[PASS] No Account Details test LoanCycles remain.")
        print("[PASS] No Account Details test closure records remain.")
        print("[PASS] No Account Details test transactions remain.")
        print("[PASS] No Account Details test batches remain.")
        print("[PASS] No Account Details test customer remains.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" ACCOUNT DETAILS TESTS COMPLETED")
    print("====================================")

# =========================================
# ACCOUNT CLOSURE AND RENEWAL SERVICE TESTS
# =========================================

def test_account_closure_and_renewal_service():

    customer_ids = []
    account_ids = []

    print("\n====================================")
    print(" ACCOUNT CLOSURE AND RENEWAL TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find an active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # Helper: Create customer and account
            # ---------------------------------

            def create_test_account(customer_name):

                mobile = (
                    "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
                )

                customer = create_customer(
                    db,
                    CustomerCreate(
                        full_name=customer_name,
                        mobile_number=mobile,
                        area="Chennai",
                        notes="Temporary closure test",
                    ),
                    owner.id,
                )

                customer_ids.append(customer.id)

                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer.id,
                        assignment_method="AUTO",
                        initial_loan=make_initial_loan_payload(),
                    ),
                    owner.id,
                )

                account_ids.append(account.id)

                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert cycle is not None

                return customer, account, cycle

            # ---------------------------------
            # Helper: Fully repay a cycle
            # ---------------------------------

            def fully_repay_cycle(customer, cycle):

                batch = CollectionBatch(
                    customer_id=customer.id,
                    idempotency_key=uuid.uuid4(),
                    submitted_by=owner.id,
                )

                db.add(batch)
                db.flush()

                db.add(
                    CollectionTransaction(
                        batch_id=batch.id,
                        loan_cycle_id=cycle.id,
                        amount=Decimal("100000.00"),
                        payment_method="CASH",
                        collection_date=date.today(),
                        created_by=owner.id,
                    )
                )

                db.flush()

            # =================================
            # TEST 1: PERMANENT ACCOUNT CLOSURE
            # =================================

            print("\n--- TEST 1: PERMANENT CLOSURE ---")

            customer, account, cycle = create_test_account(
                "Permanent Closure Test"
            )

            # Verify before repayment.

            verification = verify_account_closure(
                db,
                account.id,
            )

            assert verification["eligible_for_closure"] is False

            assert verification["available_actions"] == []

            assert Decimal(
                verification["outstanding_amount"]
            ) == Decimal("100000.00")

            print(
                "[PASS] Unpaid account correctly identified as ineligible for closure."
            )
            # Repay the complete principal.
            fully_repay_cycle(customer, cycle)

            verification = verify_account_closure(
                db,
                account.id,
            )

            assert verification["eligible_for_closure"] is True
            assert Decimal(
                verification["outstanding_amount"]
            ) == Decimal("0.00")

            print("[PASS] Fully paid account verified.")

            # Permanently close the account.
            process_account_closure(
                db=db,
                account_id=account.id,
                closure_type="COMPLETELY_CLOSED",
                modified_by=owner.id,
                notes="Permanent closure integration test",
            )

            db.refresh(account)
            db.refresh(cycle)

            assert account.status == "CLOSED"
            assert cycle.status == "CLOSED"

            closure = db.scalar(
                select(Closure).where(
                    Closure.loan_cycle_id == cycle.id
                )
            )

            assert closure is not None
            assert closure.closure_type == "COMPLETELY_CLOSED"

            print("[PASS] Account status changed to CLOSED.")
            print("[PASS] LoanCycle status changed to CLOSED.")
            print("[PASS] Permanent closure record created.")

            # =================================
            # TEST 2: ACCOUNT RENEWAL
            # =================================

            print("\n--- TEST 2: ACCOUNT RENEWAL ---")

            customer, account, cycle = create_test_account(
                "Renewal Test Customer"
            )

            fully_repay_cycle(customer, cycle)

            verification = verify_account_closure(
                db,
                account.id,
            )

            assert verification["eligible_for_closure"] is True

            print("[PASS] Renewal account fully repaid.")

            renewal_data = LoanCycleRenewalCreate(
                disbursement_date=date.today(),
                disbursement_method="CASH",
            )

            result = process_account_closure(
                db=db,
                account_id=account.id,
                closure_type="RENEWED",
                modified_by=owner.id,
                notes="Renewal integration test",
                renewal_data=renewal_data,
            )

            # ---------------------------------
            # Verify account remains active
            # ---------------------------------

            db.refresh(account)
            assert account.status == "ACTIVE"

            print("[PASS] Account remains ACTIVE after renewal.")

            # ---------------------------------
            # Verify previous cycle is closed
            # ---------------------------------

            db.refresh(cycle)
            assert cycle.status == "CLOSED"

            old_closure = db.scalar(
                select(Closure).where(
                    Closure.loan_cycle_id == cycle.id
                )
            )

            assert old_closure is not None
            assert old_closure.closure_type == "RENEWED"

            print("[PASS] Previous cycle closed as RENEWED.")

            # ---------------------------------
            # Verify new cycle
            # ---------------------------------

            cycles = db.scalars(
                select(LoanCycle)
                .where(LoanCycle.account_id == account.id)
                .order_by(LoanCycle.cycle_number)
            ).all()

            assert len(cycles) == 2

            new_cycle = cycles[1]

            assert new_cycle.cycle_number == 2
            assert new_cycle.status == "ACTIVE"

            assert (
                new_cycle.principal_amount
                == cycle.principal_amount
            )

            assert new_cycle.duration_days == cycle.duration_days
            assert new_cycle.interest_rate == cycle.interest_rate

            assert new_cycle.daily_collection_amount == (
                cycle.daily_collection_amount
            )

            # New cycle must have a fresh collection history.
            new_cycle_collections = db.scalar(
                select(func.coalesce(
                    func.sum(CollectionTransaction.amount),
                    0,
                )).where(
                    CollectionTransaction.loan_cycle_id == new_cycle.id
                )
            )

            assert Decimal(str(new_cycle_collections)) == Decimal("0")

            print("[PASS] New cycle 2 created.")
            print("[PASS] Previous loan terms inherited.")
            print("[PASS] New cycle has zero collections.")

            print("\nALL CLOSURE AND RENEWAL TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Test transaction rolled back.")

    # ---------------------------------
    # Verify test data cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        for customer_id in customer_ids:

            assert verification_db.get(
                Customer,
                customer_id,
            ) is None

        print("[PASS] Test accounts cleaned up.")
        print("[PASS] Test customers cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" CLOSURE AND RENEWAL TESTS COMPLETED")
    print("====================================")

# =========================================
# CLOSURE AND RENEWAL EDGE-CASE TESTS
# =========================================



def test_account_closure_edge_cases():

    print("\n====================================")
    print(" CLOSURE AND RENEWAL EDGE CASES")
    print("====================================\n")

    customer_id = None
    account_id = None

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Closure Edge Case Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary edge-case test",
                ),
                owner.id,
            )

            customer_id = customer.id

            # ---------------------------------
            # 3. Create account and initial cycle
            # ---------------------------------

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=make_initial_loan_payload(),
                ),
                owner.id,
            )

            account_id = account.id

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None

            print("[PASS] Test account and cycle created.")

            # ---------------------------------
            # 4. Reject invalid closure decision
            # ---------------------------------

            try:

                process_account_closure(
                    db=db,
                    account_id=account.id,
                    closure_type="INVALID_DECISION",
                    modified_by=owner.id,
                )

                raise AssertionError(
                    "Invalid closure decision should be rejected."
                )

            except ValueError as exc:

                assert "Invalid closure decision" in str(exc)

            account = db.get(Account, account_id)
            cycle = db.get(LoanCycle, cycle.id)

            assert account.status == "ACTIVE"
            assert cycle.status == "ACTIVE"

            print("[PASS] Invalid closure decision rejected.")

            # ---------------------------------
            # 5. Reject renewal without details
            # ---------------------------------

            try:

                process_account_closure(
                    db=db,
                    account_id=account.id,
                    closure_type="RENEWED",
                    modified_by=owner.id,
                )

                raise AssertionError(
                    "Renewal without details should be rejected."
                )

            except ValueError as exc:

                assert "Renewal details are required" in str(exc)

            account = db.get(Account, account_id)
            cycle = db.get(LoanCycle, cycle.id)

            assert account.status == "ACTIVE"
            assert cycle.status == "ACTIVE"

            print("[PASS] Missing renewal details rejected.")

            # ---------------------------------
            # 6. Fully repay the existing cycle
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            db.add(
                CollectionTransaction(
                    batch_id=batch.id,
                    loan_cycle_id=cycle.id,
                    amount=Decimal("100000.00"),
                    payment_method="CASH",
                    collection_date=date.today(),
                    created_by=owner.id,
                )
            )

            db.flush()

            print("[PASS] Full repayment prepared.")

            # ---------------------------------
            # 7. Reject future renewal date
            # ---------------------------------

            future_renewal = LoanCycleRenewalCreate(
                disbursement_date=date.today() + timedelta(days=1),
                disbursement_method="CASH",
            )

            try:

                process_account_closure(
                    db=db,
                    account_id=account.id,
                    closure_type="RENEWED",
                    modified_by=owner.id,
                    notes="Future date rejection test",
                    renewal_data=future_renewal,
                )

                raise AssertionError(
                    "Future disbursement date should be rejected."
                )

            except ValueError as exc:

                assert "cannot be in the future" in str(exc)

            print("[PASS] Future renewal date rejected.")

            # ---------------------------------
            # 8. Verify failed renewal atomicity
            # ---------------------------------

            account = db.get(Account, account_id)

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_id,
                    LoanCycle.cycle_number == 1,
                )
            )

            closures = db.scalars(
                select(Closure).where(
                    Closure.loan_cycle_id == cycle.id
                )
            ).all()

            cycles = db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_id
                )
            ).all()

            assert account.status == "ACTIVE"
            assert cycle.status == "ACTIVE"
            assert len(closures) == 0
            assert len(cycles) == 1

            print("[PASS] Account remains ACTIVE after failed renewal.")
            print("[PASS] Original cycle remains ACTIVE.")
            print("[PASS] No closure record was created.")
            print("[PASS] No additional loan cycle was created.")

            print("\nALL CLOSURE EDGE-CASE TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Edge-case test transaction rolled back.")

    # ---------------------------------
    # 9. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        assert verification_db.get(
            Account,
            account_id,
        ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        print("[PASS] Test account cleaned up.")
        print("[PASS] Test customer cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" CLOSURE EDGE-CASE TESTS COMPLETED")
    print("====================================")

# =========================================
# CLOSURE AND RENEWAL API INTEGRATION TESTS
# =========================================

def test_account_closure_and_renewal_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    customer_id = None
    account_ids = []

    print("\n====================================")
    print(" CLOSURE AND RENEWAL API TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Closure API Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary closure API test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create three test accounts
            # ---------------------------------

            def create_test_account():

                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer_id,
                        assignment_method="AUTO",
                        initial_loan=make_initial_loan_payload(),
                    ),
                    owner.id,
                )

                account_ids.append(account.id)

                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert cycle is not None

                return account, cycle

            unpaid_account, unpaid_cycle = create_test_account()
            permanent_account, permanent_cycle = create_test_account()
            renewal_account, renewal_cycle = create_test_account()

            print("[PASS] Three test accounts and LoanCycles created.")

            # ---------------------------------
            # 4. Override database dependency
            # ---------------------------------

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                # =================================
                # TEST 1: AUTHENTICATION
                # =================================

                response = client.get(
                    f"/api/accounts/{unpaid_account.id}/closure-verification"
                )

                assert response.status_code == 401, response.text

                response = client.post(
                    f"/api/accounts/{permanent_account.id}/closure",
                    json={
                        "closure_type": "COMPLETELY_CLOSED",
                    },
                )

                assert response.status_code == 401, response.text

                print("[PASS] Unauthenticated verification rejected.")
                print("[PASS] Unauthenticated closure rejected.")

                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # =================================
                # TEST 2: NON-EXISTENT ACCOUNT
                # =================================

                response = client.get(
                    f"/api/accounts/{uuid.uuid4()}/closure-verification"
                )

                assert response.status_code == 404, response.text

                print("[PASS] Non-existent account returns 404.")

                # =================================
                # TEST 3: OUTSTANDING BALANCE
                # =================================

                response = client.get(
                    f"/api/accounts/{unpaid_account.id}/closure-verification"
                )

                assert response.status_code == 200, response.text

                verification = response.json()

                assert verification["eligible_for_closure"] is False

                assert verification["available_actions"] == []

                assert Decimal(
                    verification["outstanding_amount"]
                ) == Decimal("100000.00")

                print("[PASS] Unpaid account verification returns 200.")
                print("[PASS] Outstanding balance correctly reported.")
                print("[PASS] Closure and renewal actions unavailable.")

                # =================================
                # TEST 3B: REJECT UNPAID CLOSURE
                # =================================

                response = client.post(
                    f"/api/accounts/{unpaid_account.id}/closure",
                    json={
                        "closure_type": "COMPLETELY_CLOSED",
                        "notes": "Attempted closure with outstanding balance",
                    },
                )

                assert response.status_code == 409, response.text

                db.refresh(unpaid_account)
                db.refresh(unpaid_cycle)

                assert unpaid_account.status == "ACTIVE"
                assert unpaid_cycle.status == "ACTIVE"

                closure = db.scalar(
                    select(Closure).where(
                        Closure.loan_cycle_id == unpaid_cycle.id
                    )
                )

                assert closure is None

                print("[PASS] Direct closure of unpaid account rejected with 409.")
                print("[PASS] Account remains ACTIVE after rejected closure.")
                print("[PASS] LoanCycle remains ACTIVE after rejected closure.")
                print("[PASS] No closure record created.")

                # =================================
                # TEST 4: REQUEST VALIDATION
                # =================================

                response = client.post(
                    f"/api/accounts/{permanent_account.id}/closure",
                    json={
                        "closure_type": "INVALID_DECISION",
                    },
                )

                assert response.status_code == 422, response.text

                response = client.post(
                    f"/api/accounts/{renewal_account.id}/closure",
                    json={
                        "closure_type": "RENEWED",
                    },
                )

                assert response.status_code == 422, response.text

                print("[PASS] Invalid closure decision returns 422.")
                print("[PASS] Missing renewal details return 422.")

                # =================================
                # TEST 5: PERMANENT CLOSURE
                # =================================

                permanent_batch = CollectionBatch(
                    customer_id=customer_id,
                    idempotency_key=uuid.uuid4(),
                    submitted_by=owner.id,
                )

                db.add(permanent_batch)
                db.flush()

                db.add(
                    CollectionTransaction(
                        batch_id=permanent_batch.id,
                        loan_cycle_id=permanent_cycle.id,
                        amount=Decimal("100000.00"),
                        payment_method="CASH",
                        collection_date=date.today(),
                        created_by=owner.id,
                    )
                )

                db.commit()

                # Verify eligibility through HTTP.
                response = client.get(
                    f"/api/accounts/{permanent_account.id}/closure-verification"
                )

                assert response.status_code == 200, response.text

                verification = response.json()

                assert verification["eligible_for_closure"] is True
                assert Decimal(
                    verification["outstanding_amount"]
                ) == Decimal("0.00")

                print("[PASS] Fully repaid account verification returns 200.")

                # Process permanent closure through HTTP.
                response = client.post(
                    f"/api/accounts/{permanent_account.id}/closure",
                    json={
                        "closure_type": "COMPLETELY_CLOSED",
                        "notes": "Permanent closure API integration test",
                    },
                )

                assert response.status_code == 200, response.text

                closure_result = response.json()

                assert closure_result["account_status"] == "CLOSED"
                assert closure_result["closure_type"] == "COMPLETELY_CLOSED"
                assert closure_result["new_cycle_id"] is None

                db.refresh(permanent_account)
                db.refresh(permanent_cycle)

                assert permanent_account.status == "CLOSED"
                assert permanent_cycle.status == "CLOSED"

                closure = db.scalar(
                    select(Closure).where(
                        Closure.loan_cycle_id == permanent_cycle.id
                    )
                )

                assert closure is not None
                assert closure.closure_type == "COMPLETELY_CLOSED"

                print("[PASS] Permanent closure API returns 200.")
                print("[PASS] Account and LoanCycle statuses verified.")
                print("[PASS] Permanent closure record created.")

                # =================================
                # TEST 6: RENEWAL
                # =================================

                renewal_batch = CollectionBatch(
                    customer_id=customer_id,
                    idempotency_key=uuid.uuid4(),
                    submitted_by=owner.id,
                )

                db.add(renewal_batch)
                db.flush()

                db.add(
                    CollectionTransaction(
                        batch_id=renewal_batch.id,
                        loan_cycle_id=renewal_cycle.id,
                        amount=Decimal("100000.00"),
                        payment_method="UPI",
                        collection_date=date.today(),
                        created_by=owner.id,
                    )
                )

                db.commit()

                response = client.post(
                    f"/api/accounts/{renewal_account.id}/closure",
                    json={
                        "closure_type": "RENEWED",
                        "notes": "Renewal API integration test",
                        "renewal_data": {
                            "disbursement_date": date.today().isoformat(),
                            "disbursement_method": "CASH",
                        },
                    },
                )

                assert response.status_code == 200, response.text

                renewal_result = response.json()

                assert renewal_result["account_status"] == "ACTIVE"
                assert renewal_result["closure_type"] == "RENEWED"
                assert renewal_result["new_cycle_id"] is not None
                assert renewal_result["new_cycle_number"] == 2

                db.refresh(renewal_account)
                db.refresh(renewal_cycle)

                assert renewal_account.status == "ACTIVE"
                assert renewal_cycle.status == "CLOSED"

                renewal_cycles = db.scalars(
                    select(LoanCycle)
                    .where(
                        LoanCycle.account_id == renewal_account.id
                    )
                    .order_by(LoanCycle.cycle_number)
                ).all()

                assert len(renewal_cycles) == 2

                new_cycle = renewal_cycles[1]

                assert new_cycle.status == "ACTIVE"
                assert new_cycle.cycle_number == 2
                assert new_cycle.principal_amount == renewal_cycle.principal_amount
                assert new_cycle.duration_days == renewal_cycle.duration_days
                assert new_cycle.interest_rate == renewal_cycle.interest_rate
                assert new_cycle.daily_collection_amount == (
                    renewal_cycle.daily_collection_amount
                )

                print("[PASS] Renewal API returns 200.")
                print("[PASS] Account remains ACTIVE.")
                print("[PASS] Previous cycle is CLOSED.")
                print("[PASS] New active cycle created with inherited terms.")

                # =================================
                # TEST 7: FUTURE RENEWAL DATE
                # =================================

                future_batch = CollectionBatch(
                    customer_id=customer_id,
                    idempotency_key=uuid.uuid4(),
                    submitted_by=owner.id,
                )

                db.add(future_batch)
                db.flush()

                db.add(
                    CollectionTransaction(
                        batch_id=future_batch.id,
                        loan_cycle_id=unpaid_cycle.id,
                        amount=Decimal("100000.00"),
                        payment_method="CASH",
                        collection_date=date.today(),
                        created_by=owner.id,
                    )
                )

                db.commit()

                response = client.post(
                    f"/api/accounts/{unpaid_account.id}/closure",
                    json={
                        "closure_type": "RENEWED",
                        "notes": "Future date rejection API test",
                        "renewal_data": {
                            "disbursement_date": (
                                date.today() + timedelta(days=1)
                            ).isoformat(),
                            "disbursement_method": "CASH",
                        },
                    },
                )

                assert response.status_code == 409, response.text

                print("[PASS] Future renewal date returns 409.")

                # =================================
                # TEST 8: FAILED RENEWAL ATOMICITY
                # =================================

                db.refresh(unpaid_account)
                db.refresh(unpaid_cycle)

                assert unpaid_account.status == "ACTIVE"
                assert unpaid_cycle.status == "ACTIVE"

                failed_closure = db.scalar(
                    select(Closure).where(
                        Closure.loan_cycle_id == unpaid_cycle.id
                    )
                )

                account_cycles = db.scalars(
                    select(LoanCycle).where(
                        LoanCycle.account_id == unpaid_account.id
                    )
                ).all()

                assert failed_closure is None
                assert len(account_cycles) == 1

                print("[PASS] Failed renewal preserves account status.")
                print("[PASS] Original LoanCycle remains ACTIVE.")
                print("[PASS] No closure record created.")
                print("[PASS] No additional LoanCycle created.")

                # =================================
                # TEST 9: AUDIT LOGGING
                # =================================

                permanent_audit = db.scalar(
                    select(AuditLog).where(
                        AuditLog.record_id == permanent_account.id,
                        AuditLog.action == "ACCOUNT_COMPLETELY_CLOSED",
                    )
                )

                renewal_audit = db.scalar(
                    select(AuditLog).where(
                        AuditLog.record_id == new_cycle.id,
                        AuditLog.action == "RENEWAL_CREATE",
                    )
                )

                assert permanent_audit is not None
                assert renewal_audit is not None

                print("[PASS] Permanent closure audit verified.")
                print("[PASS] Renewal creation audit verified.")

            print("\nALL CLOSURE AND RENEWAL API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Closure API test transaction rolled back.")

    # ---------------------------------
    # 10. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        print("[PASS] All closure API test accounts cleaned up.")
        print("[PASS] Closure API test customer cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" CLOSURE AND RENEWAL API TESTS COMPLETED")
    print("====================================")

def test_effective_collection_transactions():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine

    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate

    from app.services.customer_service import create_customer
    from app.services.account_service import (
        create_account,
        get_account_details,
    )
    from app.services.loan_cycle_service import verify_account_closure
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )

    print("\n====================================")
    print(" EFFECTIVE COLLECTION TRANSACTION TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Effective Transaction Test",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create Account and LoanCycle
            # ---------------------------------

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000.00"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=(
                            date.today() - timedelta(days=1)
                        ),
                    ),
                ),
                owner.id,
            )

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None

            print("[PASS] Test Account and LoanCycle created.")

            # ---------------------------------
            # 4. Create collection batch
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            # ---------------------------------
            # 5. Create four transactions
            # ---------------------------------

            t1 = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("2000.00"),
                payment_method="CASH",
                collection_date=date.today(),
                created_by=owner.id,
            )

            t2 = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("4000.00"),
                payment_method="UPI",
                collection_date=date.today(),
                created_by=owner.id,
            )

            t3 = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("6000.00"),
                payment_method="UPI",
                collection_date=date.today(),
                created_by=owner.id,
            )

            t4 = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("2000.00"),
                payment_method="CASH",
                collection_date=date.today(),
                created_by=owner.id,
            )

            db.add_all([t1, t2, t3, t4])
            db.flush()

            print("[PASS] Four collection transactions created.")

            # ---------------------------------
            # 6. Create correction chain
            # ---------------------------------

            # T1 -> T2
            # T2 -> T3

            db.add_all([
                CollectionTransactionCorrection(
                    original_transaction_id=t1.id,
                    replacement_transaction_id=t2.id,
                    reason="First correction test",
                    corrected_by=owner.id,
                ),
                CollectionTransactionCorrection(
                    original_transaction_id=t2.id,
                    replacement_transaction_id=t3.id,
                    reason="Second correction test",
                    corrected_by=owner.id,
                ),
            ])

            db.flush()

            print("[PASS] Two-generation correction chain created.")

            # ---------------------------------
            # 7. Verify effective total
            # ---------------------------------

            total = get_effective_total_collected(
                db,
                cycle.id,
            )

            # T1 = 2,000 -> excluded
            # T2 = 4,000 -> excluded
            # T3 = 6,000 -> included
            # T4 = 2,000 -> included

            assert total == Decimal("8000.00")

            print("[PASS] Original transactions excluded.")
            print("[PASS] Latest replacement counted.")
            print("[PASS] Independent transaction counted.")
            print("[PASS] Effective total = ₹8,000.")

            # ---------------------------------
            # 8. Verify original history preserved
            # ---------------------------------

            db.refresh(t1)
            db.refresh(t2)

            assert t1.amount == Decimal("2000.00")
            assert t1.payment_method == "CASH"

            assert t2.amount == Decimal("4000.00")
            assert t2.payment_method == "UPI"

            print("[PASS] Original transaction records unchanged.")

            # ---------------------------------
            # 9. Verify Account Details
            # ---------------------------------

            details = get_account_details(
                db,
                account.id,
            )

            assert details is not None
            assert details.financial_summary is not None

            summary = details.financial_summary

            assert summary.total_collected == Decimal("8000.00")
            assert summary.outstanding_principal == Decimal("92000.00")

            print("[PASS] Account Details uses effective total.")
            print("[PASS] Account outstanding = ₹92,000.")

            # ---------------------------------
            # 10. Verify closure calculation
            # ---------------------------------

            verification = verify_account_closure(
                db,
                account.id,
            )

            assert Decimal(
                verification["total_collected"]
            ) == Decimal("8000.00")

            assert Decimal(
                verification["outstanding_amount"]
            ) == Decimal("92000.00")

            assert verification["eligible_for_closure"] is False

            print("[PASS] Closure verification uses effective total.")
            print("[PASS] Unpaid account correctly rejected.")

            # ---------------------------------
            # 11. Verify empty LoanCycle
            # ---------------------------------

            empty_total = get_effective_total_collected(
                db,
                uuid4(),
            )

            assert empty_total == Decimal("0.00")

            print("[PASS] Empty LoanCycle returns ₹0.00.")

            print("\nALL EFFECTIVE TRANSACTION TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Correction test transaction rolled back.")

def test_collection_service():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine

    from app.models.owner import Owner
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.daily_account_status import DailyAccountStatus

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
    )

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.collection_service import create_collection_batch
    from app.models.audit_log import AuditLog

    print("\n====================================")
    print(" COLLECTION SERVICE TESTS")
    print("====================================\n")


    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Collection Service Test",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create two Accounts
            # ---------------------------------

            loan_data = LoanCycleCreate(
                principal_amount=Decimal("100000.00"),
                duration_days=100,
                interest_rate=0,
                disbursement_date=(
                    date.today() - timedelta(days=3)
                ),
            )

            account1 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=loan_data,
                ),
                owner.id,
            )

            account2 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=loan_data,
                ),
                owner.id,
            )

            cycle1 = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account1.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            cycle2 = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account2.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle1 is not None
            assert cycle2 is not None

            assert Decimal(
                str(cycle1.daily_collection_amount)
            ) == Decimal("1000.00")

            print("[PASS] Two Accounts and LoanCycles created.")
            print("[PASS] Daily collection amount = ₹1,000.")

            # ---------------------------------
            # 4. Create first collection batch
            # ---------------------------------

            first_key = uuid4()

            first_batch_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=first_key,
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("2000.00"),
                        payment_method="UPI",
                    ),
                ],
            )

            first_batch = create_collection_batch(
                db,
                first_batch_data,
                owner.id,
            )

            assert first_batch is not None
            assert len(first_batch.transactions) == 2

            print("[PASS] Collection batch created.")
            print("[PASS] Multiple payments against one LoanCycle.")

            # ---------------------------------
            # 5. Verify individual transactions
            # ---------------------------------

            transactions = db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.batch_id
                    == first_batch.id
                )
            ).all()

            assert len(transactions) == 2

            total = sum(
                (transaction.amount for transaction in transactions),
                Decimal("0.00"),
            )

            assert total == Decimal("3000.00")

            print("[PASS] Two separate transactions persisted.")
            print("[PASS] Total collected = ₹3,000.")

            # ---------------------------------
            # 6. Verify daily status
            # ---------------------------------

            daily_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle1.id,
                    DailyAccountStatus.collection_date == date.today(),
                )
            )

            assert daily_status is not None
            assert daily_status.status == "COLLECTED"

            print("[PASS] DailyAccountStatus marked COLLECTED.")

            # ---------------------------------
            # 7. Verify idempotent replay
            # ---------------------------------

            replayed_batch = create_collection_batch(
                db,
                first_batch_data,
                owner.id,
            )

            assert replayed_batch.id == first_batch.id

            transaction_count = db.scalar(
                select(CollectionTransaction.id).where(
                    CollectionTransaction.batch_id == first_batch.id
                )
            )

            assert transaction_count is not None

            all_transactions = db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.batch_id == first_batch.id
                )
            ).all()

            assert len(all_transactions) == 2

            print("[PASS] Identical idempotency request replayed.")
            print("[PASS] Replay did not create duplicate transactions.")

            # ---------------------------------
            # 8. Reject conflicting idempotency payload
            # ---------------------------------

            conflicting_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=first_key,
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("4000.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    conflicting_data,
                    owner.id,
                )

                assert False, (
                    "Conflicting idempotency payload was accepted."
                )

            except ValueError as exc:

                assert "Idempotency key" in str(exc)

            print("[PASS] Conflicting idempotency payload rejected.")

            # ---------------------------------
            # 9. Create a multi-account batch
            # ---------------------------------

            multi_account_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle2.id,
                        amount=Decimal("3000.00"),
                        payment_method="UPI",
                    ),
                ],
            )

            multi_batch = create_collection_batch(
                db,
                multi_account_data,
                owner.id,
            )

            assert len(multi_batch.transactions) == 2

            print("[PASS] One batch supports multiple Accounts.")

            # ---------------------------------
            # 10. Reject payment below daily amount
            # ---------------------------------

            invalid_below_daily = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("500.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    invalid_below_daily,
                    owner.id,
                )

                assert False, "Below-daily payment was accepted."

            except ValueError as exc:

                assert "at least one full daily collection" in str(exc)

            print("[PASS] Payment below daily collection rejected.")

            # ---------------------------------
            # 11. Reject non-multiple payment
            # ---------------------------------

            invalid_multiple = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1500.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    invalid_multiple,
                    owner.id,
                )

                assert False, "Non-multiple payment was accepted."

            except ValueError as exc:

                assert "exact whole-number multiple" in str(exc)

            print("[PASS] Non-multiple payment rejected.")

            # ---------------------------------
            # 12. Reject overpayment
            # ---------------------------------

            # Cycle 1:
            # Principal       = ₹1,00,000
            # First batch      = ₹3,000
            # Multi batch      = ₹1,000
            # Outstanding      = ₹96,000

            overpayment_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("97000.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    overpayment_data,
                    owner.id,
                )

                assert False, "Overpayment was accepted."

            except ValueError as exc:

                assert "exceeds outstanding balance" in str(exc)

            print("[PASS] Overpayment rejected.")

            # ---------------------------------
            # 13. Reject collection on disbursement date
            # ---------------------------------

            disbursement_date_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=cycle1.disbursement_date,
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    disbursement_date_data,
                    owner.id,
                )

                assert False, "Disbursement-day collection accepted."

            except ValueError as exc:

                assert "must be after" in str(exc)

            print("[PASS] Disbursement-day collection rejected.")

            # ---------------------------------
            # 14. Reject inactive Account
            # ---------------------------------

            account = db.get(Account, account1.id)

            account.status = "CLOSED"
            db.commit()

            inactive_account_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    inactive_account_data,
                    owner.id,
                )

                assert False, "Inactive Account accepted."

            except ValueError as exc:

                assert "not active" in str(exc)

            account = db.get(Account, account1.id)
            account.status = "ACTIVE"
            db.commit()

            print("[PASS] Inactive Account rejected.")

            # ---------------------------------
            # 15. Reject inactive LoanCycle
            # ---------------------------------

            cycle = db.get(LoanCycle, cycle1.id)

            cycle.status = "CLOSED"
            db.commit()

            inactive_cycle_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=date.today(),
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    inactive_cycle_data,
                    owner.id,
                )

                assert False, "Inactive LoanCycle accepted."

            except ValueError as exc:

                assert "not active" in str(exc)

            cycle = db.get(LoanCycle, cycle1.id)
            cycle.status = "ACTIVE"
            db.commit()

            print("[PASS] Inactive LoanCycle rejected.")

            # ---------------------------------
            # 16. Create a LEAVE status
            # ---------------------------------

            leave_date = date.today() - timedelta(days=1)

            leave_status = DailyAccountStatus(
                loan_cycle_id=cycle1.id,
                collection_date=leave_date,
                status="LEAVE",
                leave_reason="Manual leave test",
                created_by=owner.id,
            )

            db.add(leave_status)
            db.commit()

            print("[PASS] Test LEAVE status created.")

            # ---------------------------------
            # 17. Reject leave override without confirmation
            # ---------------------------------

            leave_without_confirmation = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=leave_date,
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    leave_without_confirmation,
                    owner.id,
                )

                assert False, "Unconfirmed leave override accepted."

            except ValueError as exc:

                assert "confirmation is required" in str(exc)

            print("[PASS] Unconfirmed LEAVE override rejected.")

            # ---------------------------------
            # 18. Accept confirmed leave override
            # ---------------------------------

            leave_with_confirmation = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                collection_date=leave_date,
                confirm_leave_override=True,
                payments=[
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),
                ],
            )

            leave_batch = create_collection_batch(
                db,
                leave_with_confirmation,
                owner.id,
            )

            assert leave_batch is not None

            db.refresh(leave_status)

            assert leave_status.status == "COLLECTED"
            assert leave_status.leave_reason is None

            print("[PASS] Confirmed LEAVE override accepted.")
            print("[PASS] Daily status changed to COLLECTED.")

            # ---------------------------------
            # 19. Verify original leave date
            # ---------------------------------

            assert leave_status.collection_date == leave_date
            # ---------------------------------
            # Verify leave override audit history
            # ---------------------------------

            leave_audit = db.scalar(
                select(AuditLog)
                .where(
                    AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                    AuditLog.record_id == leave_status.id,
                    AuditLog.action == "LEAVE_OVERRIDDEN_BY_COLLECTION",
                )
            )

            assert leave_audit is not None

            assert leave_audit.modified_by == owner.id

            assert leave_audit.old_values["status"] == "LEAVE"
            assert leave_audit.old_values["leave_reason"] == "Manual leave test"
            assert leave_audit.old_values["created_by"] == str(owner.id)
            assert leave_audit.old_values["created_at"] is not None

            assert leave_audit.new_values["status"] == "COLLECTED"

            assert leave_audit.reason is not None

            print("[PASS] Leave override audit record exists.")
            print("[PASS] Original leave reason preserved in audit.")
            print("[PASS] Original leave creator and timestamp preserved.")
            print("[PASS] Collection override recorded in audit.")

            print("[PASS] Original collection date preserved.")

            # ---------------------------------
            # Atomic rollback verification
            # ---------------------------------

            rollback_key = uuid4()

            rollback_date = date.today() - timedelta(days=2)

            rollback_data = CollectionBatchCreate(
                customer_id=customer.id,
                idempotency_key=rollback_key,
                collection_date=rollback_date,
                payments=[
                    # Valid payment for cycle 2.
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle2.id,
                        amount=Decimal("1000.00"),
                        payment_method="CASH",
                    ),

                    # Invalid payment for cycle 1.
                    CollectionPaymentCreate(
                        loan_cycle_id=cycle1.id,
                        amount=Decimal("500.00"),
                        payment_method="UPI",
                    ),
                ],
            )

            try:

                create_collection_batch(
                    db,
                    rollback_data,
                    owner.id,
                )

                assert False, "Invalid multi-payment batch was accepted."

            except ValueError as exc:

                assert "at least one full daily collection" in str(exc)

            # Batch must not exist.
            rollback_batch = db.scalar(
                select(CollectionBatch).where(
                    CollectionBatch.idempotency_key == rollback_key
                )
            )

            assert rollback_batch is None

            # No transaction should have been created for cycle 2.
            rollback_transactions = db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.loan_cycle_id == cycle2.id,
                    CollectionTransaction.collection_date == rollback_date,
                )
            ).all()

            assert len(rollback_transactions) == 0

            # No daily status should have been created.
            rollback_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle2.id,
                    DailyAccountStatus.collection_date == rollback_date,
                )
            )

            assert rollback_status is None

            print("[PASS] Invalid multi-payment batch rejected.")
            print("[PASS] No partial CollectionBatch persisted.")
            print("[PASS] No partial CollectionTransaction persisted.")
            print("[PASS] No partial DailyAccountStatus persisted.")

            # ---------------------------------
            # 20. Final verification
            # ---------------------------------

            print("\nALL COLLECTION SERVICE TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Collection service test transaction rolled back.")

def test_collection_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    customer_id = None
    account_ids = []

    print("\n====================================")
    print(" COLLECTION API TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Collection API Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary collection API test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create two test accounts
            # ---------------------------------

            def create_test_account():

                account = create_account(
                db,
                AccountCreate(
                    customer_id=customer_id,
                    assignment_method="AUTO",
                    initial_loan={
                        **make_initial_loan_payload(),
                        "disbursement_date": (
                            date.today() - timedelta(days=1)
                        ).isoformat(),
                    },
                ),
                owner.id,
            )

                account_ids.append(account.id)

                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert cycle is not None

                return account, cycle

            account_one, cycle_one = create_test_account()
            account_two, cycle_two = create_test_account()

            print("[PASS] Two test accounts and LoanCycles created.")

            # ---------------------------------
            # 4. Override database dependency
            # ---------------------------------

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                # =================================
                # TEST 1: AUTHENTICATION
                # =================================

                payload = {
                    "customer_id": str(customer_id),
                    "idempotency_key": str(uuid.uuid4()),
                    "collection_date": date.today().isoformat(),
                    "payments": [
                        {
                            "loan_cycle_id": str(cycle_one.id),
                            "amount": "1000.00",
                            "payment_method": "CASH",
                        }
                    ],
                }

                response = client.post(
                    "/api/collections",
                    json=payload,
                )

                assert response.status_code == 401, response.text

                print("[PASS] Unauthenticated collection rejected.")

                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # =================================
                # TEST 2: VALID COLLECTION BATCH
                # =================================

                payload = {
                    "customer_id": str(customer_id),
                    "idempotency_key": str(uuid.uuid4()),
                    "collection_date": date.today().isoformat(),
                    "payments": [
                        {
                            "loan_cycle_id": str(cycle_one.id),
                            "amount": "1000.00",
                            "payment_method": "CASH",
                        },
                        {
                            "loan_cycle_id": str(cycle_one.id),
                            "amount": "2000.00",
                            "payment_method": "UPI",
                        },
                    ],
                }

                response = client.post(
                    "/api/collections",
                    json=payload,
                )

                assert response.status_code == 201, response.text

                result = response.json()

                batch_id = result["id"]

                assert result["customer_id"] == str(customer_id)
                assert len(result["transactions"]) == 2

                assert sum(
                    Decimal(item["amount"])
                    for item in result["transactions"]
                ) == Decimal("3000.00")

                print("[PASS] Collection batch created through API.")
                print("[PASS] Multiple payments for same LoanCycle accepted.")
                print("[PASS] Payment amounts correctly returned.")

                # =================================
                # TEST 3: DAILY STATUS
                # =================================

                status_record = db.scalar(
                    select(DailyAccountStatus).where(
                        DailyAccountStatus.loan_cycle_id == cycle_one.id,
                        DailyAccountStatus.collection_date == date.today(),
                    )
                )

                assert status_record is not None
                assert status_record.status == "COLLECTED"

                print("[PASS] DailyAccountStatus marked COLLECTED.")

                # =================================
                # TEST 4: IDEMPOTENCY REPLAY
                # =================================

                response = client.post(
                    "/api/collections",
                    json=payload,
                )

                assert response.status_code == 201, response.text

                replay_result = response.json()

                assert replay_result["id"] == batch_id

                transaction_count = db.query(
                    CollectionTransaction
                ).filter(
                    CollectionTransaction.batch_id == batch_id
                ).count()

                assert transaction_count == 2

                print("[PASS] Identical idempotency request replayed.")
                print("[PASS] No duplicate transactions created.")

                # =================================
                # TEST 5: IDEMPOTENCY CONFLICT
                # =================================

                conflicting_payload = {
                    **payload,
                    "payments": [
                        {
                            "loan_cycle_id": str(cycle_one.id),
                            "amount": "4000.00",
                            "payment_method": "CASH",
                        }
                    ],
                }

                response = client.post(
                    "/api/collections",
                    json=conflicting_payload,
                )

                assert response.status_code == 409, response.text

                print("[PASS] Conflicting idempotency payload rejected.")

                # =================================
                # TEST 6: MULTIPLE ACCOUNTS
                # =================================

                multi_account_payload = {
                    "customer_id": str(customer_id),
                    "idempotency_key": str(uuid.uuid4()),
                    "collection_date": date.today().isoformat(),
                    "payments": [
                        {
                            "loan_cycle_id": str(cycle_one.id),
                            "amount": "1000.00",
                            "payment_method": "UPI",
                        },
                        {
                            "loan_cycle_id": str(cycle_two.id),
                            "amount": "2000.00",
                            "payment_method": "CASH",
                        },
                    ],
                }

                response = client.post(
                    "/api/collections",
                    json=multi_account_payload,
                )

                assert response.status_code == 201, response.text

                multi_result = response.json()

                assert len(multi_result["transactions"]) == 2

                cycle_ids = {
                    item["loan_cycle_id"]
                    for item in multi_result["transactions"]
                }

                assert cycle_ids == {
                    str(cycle_one.id),
                    str(cycle_two.id),
                }

                print("[PASS] Multiple accounts accepted in one batch.")

                # =================================
                # TEST 7: BELOW DAILY COLLECTION
                # =================================

                invalid_payload = {
                    "customer_id": str(customer_id),
                    "idempotency_key": str(uuid.uuid4()),
                    "collection_date": date.today().isoformat(),
                    "payments": [
                        {
                            "loan_cycle_id": str(cycle_one.id),
                            "amount": "500.00",
                            "payment_method": "CASH",
                        }
                    ],
                }

                response = client.post(
                    "/api/collections",
                    json=invalid_payload,
                )

                assert response.status_code == 409, response.text

                print("[PASS] Below-daily collection rejected.")

                # =================================
                # TEST 8: INVALID MULTIPLE
                # =================================

                invalid_payload["idempotency_key"] = str(uuid.uuid4())

                invalid_payload["payments"][0]["amount"] = "1500.00"

                response = client.post(
                    "/api/collections",
                    json=invalid_payload,
                )

                assert response.status_code == 409, response.text

                print("[PASS] Non-multiple payment rejected.")

                # =================================
                # TEST 9: UNKNOWN CUSTOMER
                # =================================

                unknown_payload = {
                    "customer_id": str(uuid.uuid4()),
                    "idempotency_key": str(uuid.uuid4()),
                    "collection_date": date.today().isoformat(),
                    "payments": [
                        {
                            "loan_cycle_id": str(cycle_one.id),
                            "amount": "1000.00",
                            "payment_method": "CASH",
                        }
                    ],
                }

                response = client.post(
                    "/api/collections",
                    json=unknown_payload,
                )

                assert response.status_code == 404, response.text

                print("[PASS] Unknown customer returns 404.")

            print("\nALL COLLECTION API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Collection API test transaction rolled back.")

    # ---------------------------------
    # 10. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        print("[PASS] All collection API test accounts cleaned up.")
        print("[PASS] Collection API test customer cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" COLLECTION API TESTS COMPLETED")
    print("====================================")

def test_leave_service():

    from uuid import uuid4

    from sqlalchemy import func, select, func
    from sqlalchemy.orm import Session

    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.leave_service import (
        mark_customer_leave,
        mark_account_leave,
    )

    print("\n====================================")
    print(" LEAVE SERVICE TESTS")
    print("====================================\n")

    customer_id = None
    account_ids = []

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Leave Service Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create four Accounts
            # ---------------------------------

            loan_data = LoanCycleCreate(
                principal_amount=Decimal("100000.00"),
                duration_days=100,
                interest_rate=0,
                disbursement_date=date.today() - timedelta(days=3),
            )

            accounts = []

            for _ in range(4):

                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer.id,
                        assignment_method="AUTO",
                        initial_loan=loan_data,
                    ),
                    owner.id,
                )

                accounts.append(account)
                account_ids.append(account.id)

            cycles = []

            for account in accounts:

                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert cycle is not None
                cycles.append(cycle)

            cycle1, cycle2, cycle3, cycle4 = cycles

            print("[PASS] Four Accounts and active LoanCycles created.")

            # ---------------------------------
            # 4. Prepare existing daily statuses
            # ---------------------------------

            selected_date = date.today()

            collected_status = DailyAccountStatus(
                loan_cycle_id=cycle1.id,
                collection_date=selected_date,
                status="COLLECTED",
                created_by=owner.id,
            )

            existing_leave = DailyAccountStatus(
                loan_cycle_id=cycle2.id,
                collection_date=selected_date,
                status="LEAVE",
                leave_reason="Previously marked leave",
                created_by=owner.id,
            )

            db.add_all([
                collected_status,
                existing_leave,
            ])

            db.flush()

            print("[PASS] Existing COLLECTED and LEAVE statuses prepared.")

            # ---------------------------------
            # TEST 1: CUSTOMER-LEVEL LEAVE
            # ---------------------------------

            result = mark_customer_leave(
                db,
                customer_id=customer.id,
                collection_date=selected_date,
                marked_by=owner.id,
                reason="  Family function  ",
            )

            assert result["created_count"] == 2
            assert result["skipped_count"] == 2

            print("[PASS] Customer-level leave created for unmarked cycles.")
            print("[PASS] Existing statuses were preserved.")

            # ---------------------------------
            # 5. Verify individual statuses
            # ---------------------------------

            status1 = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle1.id,
                    DailyAccountStatus.collection_date == selected_date,
                )
            )

            status2 = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle2.id,
                    DailyAccountStatus.collection_date == selected_date,
                )
            )

            status3 = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle3.id,
                    DailyAccountStatus.collection_date == selected_date,
                )
            )

            status4 = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle4.id,
                    DailyAccountStatus.collection_date == selected_date,
                )
            )

            assert status1.status == "COLLECTED"
            assert status2.status == "LEAVE"
            assert status2.leave_reason == "Previously marked leave"

            assert status3.status == "LEAVE"
            assert status3.leave_reason == "Family function"

            assert status4.status == "LEAVE"
            assert status4.leave_reason == "Family function"

            print("[PASS] Existing COLLECTED status unchanged.")
            print("[PASS] Existing LEAVE status and reason unchanged.")
            print("[PASS] New leave reason trimmed and stored correctly.")

            # ---------------------------------
            # TEST 2: CUSTOMER-LEVEL DUPLICATE
            # ---------------------------------

            duplicate_result = mark_customer_leave(
                db,
                customer_id=customer.id,
                collection_date=selected_date,
                marked_by=owner.id,
                reason="Another reason",
            )

            assert duplicate_result["created_count"] == 0
            assert duplicate_result["skipped_count"] == 4

            print("[PASS] Duplicate customer leave creates no records.")

            # ---------------------------------
            # TEST 3: ACCOUNT-LEVEL BACKDATED LEAVE
            # ---------------------------------

            backdated_date = date.today() - timedelta(days=1)

            account_result = mark_account_leave(
                db,
                account_id=accounts[3].id,
                collection_date=backdated_date,
                marked_by=owner.id,
                reason="Personal work",
            )

            assert account_result["created_count"] == 1
            assert account_result["skipped_count"] == 0

            backdated_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle4.id,
                    DailyAccountStatus.collection_date == backdated_date,
                )
            )

            assert backdated_status is not None
            assert backdated_status.status == "LEAVE"
            assert backdated_status.leave_reason == "Personal work"

            print("[PASS] Account-level backdated leave accepted.")

            # ---------------------------------
            # TEST 4: ACCOUNT-LEVEL DUPLICATE
            # ---------------------------------

            duplicate_account_result = mark_account_leave(
                db,
                account_id=accounts[3].id,
                collection_date=backdated_date,
                marked_by=owner.id,
                reason="Duplicate",
            )

            assert duplicate_account_result["created_count"] == 0
            assert duplicate_account_result["skipped_count"] == 1

            print("[PASS] Duplicate account leave creates no records.")

            # ---------------------------------
            # TEST 5: FUTURE DATE REJECTION
            # ---------------------------------

            try:

                mark_customer_leave(
                    db,
                    customer_id=customer.id,
                    collection_date=date.today() + timedelta(days=1),
                    marked_by=owner.id,
                )

                raise AssertionError(
                    "Future leave date was accepted."
                )

            except ValueError as error:

                assert "future" in str(error).lower()

            print("[PASS] Future leave date rejected.")

            # ---------------------------------
            # TEST 6: INVALID REASON
            # ---------------------------------

            try:

                mark_account_leave(
                    db,
                    account_id=accounts[0].id,
                    collection_date=selected_date,
                    marked_by=owner.id,
                    reason="X" * 501,
                )

                raise AssertionError(
                    "Leave reason exceeding 500 characters was accepted."
                )

            except ValueError as error:

                assert "500" in str(error)

            print("[PASS] Leave reason exceeding 500 characters rejected.")

            # ---------------------------------
            # TEST 7: INACTIVE ACCOUNT
            # ---------------------------------

            accounts[0].status = "CLOSED"
            db.flush()

            try:

                mark_account_leave(
                    db,
                    account_id=accounts[0].id,
                    collection_date=date.today() + timedelta(days=-1),
                    marked_by=owner.id,
                )

                raise AssertionError(
                    "Inactive Account accepted for leave."
                )

            except ValueError as error:

                assert "active" in str(error).lower()

            print("[PASS] Inactive Account rejected.")

            # ---------------------------------
            # TEST 8: AUDIT VERIFICATION
            # ---------------------------------

            leave_audit_count = db.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                    AuditLog.action == "LEAVE_MARKED",
                    AuditLog.record_id.in_([
                        status3.id,
                        status4.id,
                        backdated_status.id,
                    ]),
                )
            )

            assert leave_audit_count == 3

            print("[PASS] Audit records created for new leave statuses.")

            # ---------------------------------
            # TEST 9: NO FINANCIAL TRANSACTIONS
            # ---------------------------------

            from app.models.collection_transaction import (
                CollectionTransaction,
            )
            from app.models.collection_batch import CollectionBatch

            transaction_count = db.scalar(
                select(func.count(CollectionTransaction.id))
                .join(
                    LoanCycle,
                    LoanCycle.id == CollectionTransaction.loan_cycle_id,
                )
                .where(
                    LoanCycle.account_id.in_(account_ids)
                )
            )

            batch_count = db.scalar(
                select(func.count(CollectionBatch.id)).where(
                    CollectionBatch.customer_id == customer.id
                )
            )

            assert transaction_count == 0
            assert batch_count == 0

            print("[PASS] Leave created no CollectionTransactions.")
            print("[PASS] Leave created no CollectionBatches.")

            print("\nALL LEAVE SERVICE TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Leave service test transaction rolled back.")

    # ---------------------------------
    # 10. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        print("[PASS] All Leave test accounts cleaned up.")
        print("[PASS] Leave test customer cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" LEAVE SERVICE TESTS COMPLETED")
    print("====================================")

def test_leave_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    customer_id = None
    account_ids = []

    print("\n====================================")
    print(" LEAVE API TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Leave API Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create three test Accounts
            # ---------------------------------

            accounts = []
            cycles = []

            for _ in range(3):

                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer_id,
                        assignment_method="AUTO",
                        initial_loan={
                            **make_initial_loan_payload(),
                            "disbursement_date": (
                                date.today() - timedelta(days=3)
                            ).isoformat(),
                        },
                    ),
                    owner.id,
                )

                accounts.append(account)
                account_ids.append(account.id)

                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert cycle is not None
                cycles.append(cycle)

            print("[PASS] Three test Accounts and LoanCycles created.")

            # ---------------------------------
            # 4. Prepare existing statuses
            # ---------------------------------

            selected_date = date.today()

            db.add_all([
                DailyAccountStatus(
                    loan_cycle_id=cycles[0].id,
                    collection_date=selected_date,
                    status="COLLECTED",
                    created_by=owner.id,
                ),
                DailyAccountStatus(
                    loan_cycle_id=cycles[1].id,
                    collection_date=selected_date,
                    status="LEAVE",
                    leave_reason="Existing leave",
                    created_by=owner.id,
                ),
            ])

            db.flush()

            print("[PASS] Existing statuses prepared.")

            # ---------------------------------
            # 5. Override dependencies
            # ---------------------------------

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db
            app.dependency_overrides[get_current_owner] = lambda: owner

            with TestClient(app) as client:

                customer_payload = {
                    "customer_id": str(customer_id),
                    "collection_date": selected_date.isoformat(),
                    "reason": "Family function",
                }

                # =================================
                # TEST 1: AUTHENTICATION
                # =================================

                app.dependency_overrides.pop(
                    get_current_owner,
                    None,
                )

                response = client.post(
                    "/api/collections/leave/customer",
                    json=customer_payload,
                )

                assert response.status_code == 401, response.text

                print("[PASS] Unauthenticated customer Leave rejected.")

                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # =================================
                # TEST 2: CUSTOMER-LEVEL LEAVE
                # =================================

                response = client.post(
                    "/api/collections/leave/customer",
                    json=customer_payload,
                )

                assert response.status_code == 200, response.text

                result = response.json()

                assert result["customer_id"] == str(customer_id)
                assert result["account_id"] is None
                assert result["created_count"] == 1
                assert result["skipped_count"] == 2
                assert len(result["statuses"]) == 1

                print("[PASS] Customer-level Leave API.")
                print("[PASS] Existing statuses skipped correctly.")

                # =================================
                # TEST 3: VERIFY DATABASE STATUS
                # =================================

                created_status = db.scalar(
                    select(DailyAccountStatus).where(
                        DailyAccountStatus.loan_cycle_id == cycles[2].id,
                        DailyAccountStatus.collection_date == selected_date,
                    )
                )

                assert created_status is not None
                assert created_status.status == "LEAVE"
                assert created_status.leave_reason == "Family function"

                print("[PASS] Customer Leave persisted correctly.")

                # =================================
                # TEST 4: ACCOUNT-LEVEL DUPLICATE
                # =================================

                account_payload = {
                    "account_id": str(accounts[2].id),
                    "collection_date": selected_date.isoformat(),
                    "reason": "Duplicate request",
                }

                response = client.post(
                    "/api/collections/leave/account",
                    json=account_payload,
                )

                assert response.status_code == 200, response.text

                result = response.json()

                assert result["account_id"] == str(accounts[2].id)
                assert result["customer_id"] is None
                assert result["created_count"] == 0
                assert result["skipped_count"] == 1

                print("[PASS] Account-level duplicate Leave handled.")

                # =================================
                # TEST 5: ACCOUNT-LEVEL BACKDATED
                # =================================

                backdated_payload = {
                    "account_id": str(accounts[2].id),
                    "collection_date": (
                        date.today() - timedelta(days=1)
                    ).isoformat(),
                    "reason": "Personal work",
                }

                response = client.post(
                    "/api/collections/leave/account",
                    json=backdated_payload,
                )

                assert response.status_code == 200, response.text

                result = response.json()

                assert result["created_count"] == 1
                assert result["skipped_count"] == 0

                print("[PASS] Account-level backdated Leave API.")

                # =================================
                # TEST 6: UNKNOWN CUSTOMER
                # =================================

                invalid_customer_payload = {
                    **customer_payload,
                    "customer_id": str(uuid.uuid4()),
                }

                response = client.post(
                    "/api/collections/leave/customer",
                    json=invalid_customer_payload,
                )

                assert response.status_code == 404, response.text

                print("[PASS] Unknown customer returns 404.")

                # =================================
                # TEST 7: UNKNOWN ACCOUNT
                # =================================

                invalid_account_payload = {
                    "account_id": str(uuid.uuid4()),
                    "collection_date": selected_date.isoformat(),
                }

                response = client.post(
                    "/api/collections/leave/account",
                    json=invalid_account_payload,
                )

                assert response.status_code == 404, response.text

                print("[PASS] Unknown account returns 404.")

                # =================================
                # TEST 8: FUTURE DATE
                # =================================

                future_payload = {
                    **customer_payload,
                    "collection_date": (
                        date.today() + timedelta(days=1)
                    ).isoformat(),
                }

                response = client.post(
                    "/api/collections/leave/customer",
                    json=future_payload,
                )

                assert response.status_code == 422, response.text

                print("[PASS] Future Leave date returns 422.")

                # =================================
                # TEST 9: INVALID REASON
                # =================================

                invalid_reason_payload = {
                    **account_payload,
                    "reason": "X" * 501,
                }

                response = client.post(
                    "/api/collections/leave/account",
                    json=invalid_reason_payload,
                )

                assert response.status_code == 422, response.text

                print("[PASS] Oversized Leave reason returns 422.")

                # =================================
                # TEST 10: INACTIVE ACCOUNT
                # =================================

                accounts[0].status = "CLOSED"
                db.flush()

                inactive_payload = {
                    "account_id": str(accounts[0].id),
                    "collection_date": (
                        date.today() - timedelta(days=1)
                    ).isoformat(),
                }

                response = client.post(
                    "/api/collections/leave/account",
                    json=inactive_payload,
                )

                assert response.status_code == 409, response.text

                print("[PASS] Inactive Account returns 409.")

            print("\nALL LEAVE API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Leave API test transaction rolled back.")

    # ---------------------------------
    # 11. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        print("[PASS] All Leave API test accounts cleaned up.")
        print("[PASS] Leave API test customer cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" LEAVE API TESTS COMPLETED")
    print("====================================")


def test_daily_collection_read_service():

    print("\n====================================")
    print(" DAILY COLLECTION READ SERVICE TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        customer_id = None
        account_ids = []

        try:

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            customer = Customer(
                full_name="Daily Read Test Customer",
                mobile_number=str(
                    uuid.uuid4().int
                )[:10],
                area="Test Area",
                status="ACTIVE",
            )

            db.add(customer)
            db.flush()

            customer_id = customer.id

            test_date = date.today() - timedelta(days=1)

            # ----------------------------------
            # Create three accounts and cycles
            # ----------------------------------

            cycles = []

            for account_number in range(1, 4):

                account = Account(
                    customer_id=customer.id,
                    account_number=account_number,
                    status="ACTIVE",
                )

                db.add(account)
                db.flush()

                account_ids.append(account.id)

                cycle = LoanCycle(
                    account_id=account.id,
                    cycle_number=1,
                    principal_amount=Decimal("100000.00"),
                    duration_days=100,
                    interest_rate=0,
                    upfront_interest=Decimal("0.00"),
                    net_handover_amount=Decimal("100000.00"),
                    disbursement_date=test_date - timedelta(days=10),
                    daily_collection_amount=Decimal("1000.00"),
                    status="ACTIVE",
                    created_by=owner.id,
                )

                db.add(cycle)
                db.flush()

                cycles.append(cycle)

            # ----------------------------------
            # Seed daily statuses
            # ----------------------------------

            collected_status = DailyAccountStatus(
                loan_cycle_id=cycles[0].id,
                collection_date=test_date,
                status="COLLECTED",
                created_by=owner.id,
            )

            leave_status = DailyAccountStatus(
                loan_cycle_id=cycles[1].id,
                collection_date=test_date,
                status="LEAVE",
                leave_reason="Personal work",
                created_by=owner.id,
            )

            db.add_all([
                collected_status,
                leave_status,
            ])

            db.flush()

            # ----------------------------------
            # Create a batch and transactions
            # ----------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            transaction_one = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycles[0].id,
                amount=Decimal("1000.00"),
                payment_method="CASH",
                collection_date=test_date,
                created_by=owner.id,
            )

            transaction_two = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycles[0].id,
                amount=Decimal("2000.00"),
                payment_method="UPI",
                collection_date=test_date,
                created_by=owner.id,
            )

            db.add_all([
                transaction_one,
                transaction_two,
            ])

            db.flush()

            # ----------------------------------
            # 1. ALL filter
            # ----------------------------------

            all_result = get_daily_collection_list(
                db,
                test_date,
                "ALL",
            )
            # print("\n[DEBUG] Test date:", test_date)
            # print("[DEBUG] Customer ID:", customer.id)
            # print("[DEBUG] Customer status:", customer.status)

            # print("[DEBUG] Accounts:", [
            #     (account.id, account.status)
            #     for account in db.scalars(
            #         select(Account).where(
            #             Account.customer_id == customer.id
            #         )
            #     ).all()
            # ])

            # print("[DEBUG] LoanCycles:", [
            #     (cycle.id, cycle.status, cycle.disbursement_date)
            #     for cycle in db.scalars(
            #         select(LoanCycle).where(
            #             LoanCycle.account_id.in_(account_ids)
            #         )
            #     ).all()
            # ])

            # print("[DEBUG] ALL result:", all_result)

            test_customer_result = next(
                (
                    item
                    for item in all_result["customers"]
                    if item["customer_id"] == customer.id
                ),
                None,
            )

            assert test_customer_result is not None
            assert test_customer_result["total_accounts"] == 3
            assert test_customer_result["matching_accounts"] == 3

            print("[PASS] ALL filter.")

            # ----------------------------------
            # 2. COLLECTED filter
            # ----------------------------------

            collected_result = get_daily_collection_list(
                db,
                test_date,
                "COLLECTED",
            )

            collected_customer = next(
                (
                    item
                    for item in collected_result["customers"]
                    if item["customer_id"] == customer.id
                ),
                None,
            )

            assert collected_customer is not None
            assert collected_customer["matching_accounts"] == 1

            print("[PASS] COLLECTED filter.")

            # ----------------------------------
            # 3. LEAVE filter
            # ----------------------------------

            leave_result = get_daily_collection_list(
                db,
                test_date,
                "LEAVE",
            )
            leave_customer = next(
                (
                    item
                    for item in leave_result["customers"]
                    if item["customer_id"] == customer.id
                ),
                None,
            )

            assert leave_customer is not None
            assert leave_customer["matching_accounts"] == 1

            print("[PASS] LEAVE filter.")

            # ----------------------------------
            # 4. UNMARKED filter
            # ----------------------------------

            unmarked_result = get_daily_collection_list(
                db,
                test_date,
                "UNMARKED",
            )

            unmarked_customer = next(
                (
                    item
                    for item in unmarked_result["customers"]
                    if item["customer_id"] == customer.id
                ),
                None,
            )

            assert unmarked_customer is not None
            assert unmarked_customer["matching_accounts"] == 1

            print("[PASS] UNMARKED filter.")

            # ----------------------------------
            # 5. Customer workspace
            # ----------------------------------

            workspace = get_customer_daily_collection(
                db,
                customer.id,
                test_date,
            )

            assert workspace["total_accounts"] == 3
            assert workspace["collected_accounts"] == 1
            assert workspace["leave_accounts"] == 1

            print("[PASS] Customer workspace.")

            # ----------------------------------
            # 6. Daily financial totals
            # ----------------------------------

            collected_account = next(
                account
                for account in workspace["accounts"]
                if account["loan_cycle_id"] == cycles[0].id
            )

            assert collected_account["total_collected"] == Decimal(
                "3000.00"
            )

            assert collected_account["outstanding_principal"] == Decimal(
                "97000.00"
            )

            assert collected_account["collected_today"] == Decimal(
                "3000.00"
            )

            assert collected_account["transactions_today"] == 2

            print("[PASS] Financial calculations.")

            # ----------------------------------
            # 7. Leave reason
            # ----------------------------------

            leave_account = next(
                account
                for account in workspace["accounts"]
                if account["loan_cycle_id"] == cycles[1].id
            )

            assert leave_account["daily_status"] == "LEAVE"
            assert leave_account["leave_reason"] == "Personal work"

            print("[PASS] Leave details.")

            # ----------------------------------
            # 8. Invalid filter
            # ----------------------------------

            try:
                get_daily_collection_list(
                    db,
                    test_date,
                    "INVALID",
                )

                raise AssertionError(
                    "Invalid filter was accepted."
                )

            except ValueError:
                pass

            print("[PASS] Invalid filter rejected.")

            # ----------------------------------
            # 9. Future date
            # ----------------------------------

            try:
                get_daily_collection_list(
                    db,
                    date.today() + timedelta(days=1),
                    "ALL",
                )

                raise AssertionError(
                    "Future date was accepted."
                )

            except ValueError:
                pass

            print("[PASS] Future date rejected.")

            # ----------------------------------
            # 10. Unknown customer
            # ----------------------------------

            try:
                get_customer_daily_collection(
                    db,
                    uuid.uuid4(),
                    test_date,
                )

                raise AssertionError(
                    "Unknown customer was accepted."
                )

            except ValueError as exc:
                assert str(exc) == "Customer not found."

            print("[PASS] Unknown customer rejected.")

            # ----------------------------------
            # 11. Unmarked is read-only
            # ----------------------------------

            status_count = db.scalar(
                select(func.count(DailyAccountStatus.id))
                .where(
                    DailyAccountStatus.loan_cycle_id.in_(
                        [cycle.id for cycle in cycles]
                    ),
                    DailyAccountStatus.collection_date == test_date,
                )
            )

            assert status_count == 2

            print("[PASS] UNMARKED creates no database record.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("[INFO] Daily read test transaction rolled back.")


def test_daily_collection_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    customer_id = None
    account_ids = []
    empty_customer_id = None

    print("\n====================================")
    print(" DAILY COLLECTION API TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customers
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Daily Collection API Test",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            customer_id = customer.id

            empty_mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            empty_customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Daily Collection Empty API Test",
                    mobile_number=empty_mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            empty_customer_id = empty_customer.id

            print("[PASS] Test customers created.")

            # ---------------------------------
            # 3. Create three active accounts
            # ---------------------------------

            cycles = []

            for _ in range(3):

                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer_id,
                        assignment_method="AUTO",
                        initial_loan={
                            **make_initial_loan_payload(),
                            "disbursement_date": (
                                date.today() - timedelta(days=1)
                            ).isoformat(),
                        },
                    ),
                    owner.id,
                )

                account_ids.append(account.id)

                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )

                assert cycle is not None

                cycles.append(cycle)

            print("[PASS] Three active accounts and LoanCycles created.")

            # ---------------------------------
            # 4. Prepare daily statuses
            # ---------------------------------

            test_date = date.today()

            collected_status = DailyAccountStatus(
                loan_cycle_id=cycles[0].id,
                collection_date=test_date,
                status="COLLECTED",
                created_by=owner.id,
            )

            leave_status = DailyAccountStatus(
                loan_cycle_id=cycles[1].id,
                collection_date=test_date,
                status="LEAVE",
                leave_reason="API test leave",
                created_by=owner.id,
            )

            db.add_all([
                collected_status,
                leave_status,
            ])

            # ---------------------------------
            # 5. Prepare collection transaction
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer_id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            transaction_amount = Decimal(
                str(cycles[0].daily_collection_amount)
            )

            transaction = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycles[0].id,
                amount=transaction_amount,
                payment_method="CASH",
                collection_date=test_date,
                created_by=owner.id,
            )

            db.add(transaction)
            db.flush()

            print("[PASS] Daily statuses and collection transaction prepared.")

            # ---------------------------------
            # 6. Capture database record counts
            # ---------------------------------

            def get_record_counts():

                return {
                    "statuses": db.scalar(
                        select(func.count()).select_from(
                            DailyAccountStatus
                        )
                    ),

                    "batches": db.scalar(
                        select(func.count()).select_from(
                            CollectionBatch
                        )
                    ),

                    "transactions": db.scalar(
                        select(func.count()).select_from(
                            CollectionTransaction
                        )
                    ),
                }

            before_counts = get_record_counts()

            # ---------------------------------
            # 7. Override dependencies
            # ---------------------------------

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                # =================================
                # TEST 1: AUTHENTICATION
                # =================================

                response = client.get(
                    "/api/collections/daily",
                    params={
                        "collection_date": test_date.isoformat(),
                    },
                )

                assert response.status_code == 401, response.text

                response = client.get(
                    f"/api/collections/daily/customers/{customer_id}",
                    params={
                        "collection_date": test_date.isoformat(),
                    },
                )

                assert response.status_code == 401, response.text

                print("[PASS] Unauthenticated daily list rejected.")
                print("[PASS] Unauthenticated customer workspace rejected.")

                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # =================================
                # TEST 2: ALL FILTER
                # =================================

                response = client.get(
                    "/api/collections/daily",
                    params={
                        "collection_date": test_date.isoformat(),
                        "status_filter": "ALL",
                    },
                )

                assert response.status_code == 200, response.text

                result = response.json()

                customer_result = next(
                    (
                        item
                        for item in result["customers"]
                        if item["customer_id"] == str(customer_id)
                    ),
                    None,
                )

                assert customer_result is not None
                assert customer_result["total_accounts"] == 3
                assert customer_result["matching_accounts"] == 3
                assert customer_result["collected_accounts"] == 1
                assert customer_result["leave_accounts"] == 1

                assert Decimal(
                    customer_result["total_collected_today"]
                ) == transaction_amount

                print("[PASS] ALL filter API.")

                # =================================
                # TEST 3: COLLECTED FILTER
                # =================================

                response = client.get(
                    "/api/collections/daily",
                    params={
                        "collection_date": test_date.isoformat(),
                        "status_filter": "COLLECTED",
                    },
                )

                assert response.status_code == 200, response.text

                result = response.json()

                customer_result = next(
                    (
                        item
                        for item in result["customers"]
                        if item["customer_id"] == str(customer_id)
                    ),
                    None,
                )

                assert customer_result is not None
                assert customer_result["matching_accounts"] == 1

                print("[PASS] COLLECTED filter API.")

                # =================================
                # TEST 4: LEAVE FILTER
                # =================================

                response = client.get(
                    "/api/collections/daily",
                    params={
                        "collection_date": test_date.isoformat(),
                        "status_filter": "LEAVE",
                    },
                )

                assert response.status_code == 200, response.text

                result = response.json()

                customer_result = next(
                    (
                        item
                        for item in result["customers"]
                        if item["customer_id"] == str(customer_id)
                    ),
                    None,
                )

                assert customer_result is not None
                assert customer_result["matching_accounts"] == 1

                print("[PASS] LEAVE filter API.")

                # =================================
                # TEST 5: UNMARKED FILTER
                # =================================

                response = client.get(
                    "/api/collections/daily",
                    params={
                        "collection_date": test_date.isoformat(),
                        "status_filter": "UNMARKED",
                    },
                )

                assert response.status_code == 200, response.text

                result = response.json()

                customer_result = next(
                    (
                        item
                        for item in result["customers"]
                        if item["customer_id"] == str(customer_id)
                    ),
                    None,
                )

                assert customer_result is not None
                assert customer_result["matching_accounts"] == 1

                print("[PASS] UNMARKED filter API.")

                # =================================
                # TEST 6: INVALID FILTER
                # =================================

                response = client.get(
                    "/api/collections/daily",
                    params={
                        "collection_date": test_date.isoformat(),
                        "status_filter": "INVALID",
                    },
                )

                assert response.status_code == 400, response.text

                print("[PASS] Invalid filter rejected.")

                # =================================
                # TEST 7: FUTURE DATE
                # =================================

                future_date = (
                    test_date + timedelta(days=1)
                )

                response = client.get(
                    "/api/collections/daily",
                    params={
                        "collection_date": future_date.isoformat(),
                    },
                )

                assert response.status_code == 400, response.text

                print("[PASS] Future collection date rejected.")

                # =================================
                # TEST 8: CUSTOMER WORKSPACE
                # =================================

                response = client.get(
                    f"/api/collections/daily/customers/{customer_id}",
                    params={
                        "collection_date": test_date.isoformat(),
                    },
                )

                assert response.status_code == 200, response.text

                workspace = response.json()

                assert workspace["customer_id"] == str(customer_id)
                assert workspace["total_accounts"] == 3
                assert len(workspace["accounts"]) == 3

                assert workspace["collected_accounts"] == 1
                assert workspace["leave_accounts"] == 1

                assert Decimal(
                    workspace["total_collected_today"]
                ) == transaction_amount

                account_result = next(
                    (
                        item
                        for item in workspace["accounts"]
                        if item["loan_cycle_id"] == str(cycles[0].id)
                    ),
                    None,
                )

                assert account_result is not None
                assert account_result["daily_status"] == "COLLECTED"

                assert Decimal(
                    account_result["collected_today"]
                ) == transaction_amount

                assert account_result["transactions_today"] == 1

                assert Decimal(
                    account_result["total_collected"]
                ) == transaction_amount

                assert Decimal(
                    account_result["outstanding_principal"]
                ) == (
                    Decimal(str(cycles[0].principal_amount))
                    - transaction_amount
                )

                print("[PASS] Customer workspace API.")
                print("[PASS] Account financial details API response.")

                # =================================
                # TEST 9: UNKNOWN CUSTOMER
                # =================================

                response = client.get(
                    f"/api/collections/daily/customers/{uuid.uuid4()}",
                    params={
                        "collection_date": test_date.isoformat(),
                    },
                )

                assert response.status_code == 404, response.text

                print("[PASS] Unknown customer returns 404.")

                # =================================
                # TEST 10: CUSTOMER WITHOUT ACCOUNTS
                # =================================

                response = client.get(
                    f"/api/collections/daily/customers/{empty_customer_id}",
                    params={
                        "collection_date": test_date.isoformat(),
                    },
                )

                assert response.status_code == 200, response.text

                empty_result = response.json()

                assert empty_result["customer_id"] == str(
                    empty_customer_id
                )

                assert empty_result["total_accounts"] == 0
                assert empty_result["accounts"] == []

                print("[PASS] Customer without accounts returns empty workspace.")

            # =================================
            # TEST 11: READ-ONLY INTEGRITY
            # =================================

            after_counts = get_record_counts()

            assert before_counts == after_counts

            print("[PASS] GET APIs created no financial or status records.")

            print("\nALL DAILY COLLECTION API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Daily Collection API test transaction rolled back.")

    # ---------------------------------
    # 12. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        for account_id in account_ids:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        assert verification_db.get(
            Customer,
            empty_customer_id,
        ) is None

        print("[PASS] Daily Collection API test accounts cleaned up.")
        print("[PASS] Daily Collection API test customers cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" DAILY COLLECTION API TESTS COMPLETED")
    print("====================================")

def test_collection_correction_service():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select, func
    from sqlalchemy.orm import Session

    from app.db.database import engine

    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import CollectionCorrectionCreate

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )

    print("\n====================================")
    print(" COLLECTION CORRECTION SERVICE TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # =================================
            # 1. FIND ACTIVE OWNER
            # =================================

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # =================================
            # 2. CREATE CUSTOMER
            # =================================

            mobile = (
                "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Correction Service Test",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            print("[PASS] Test customer created.")

            # =================================
            # 3. CREATE ACCOUNT AND LOAN CYCLE
            # =================================

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000.00"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=(
                            date.today() - timedelta(days=5)
                        ),
                    ),
                ),
                owner.id,
            )

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None

            print("[PASS] Account and LoanCycle created.")

            # =================================
            # 4. PREPARE THREE DATES
            # =================================

            original_date = date.today() - timedelta(days=3)
            replacement_date_1 = date.today() - timedelta(days=2)
            replacement_date_2 = date.today() - timedelta(days=1)

            # =================================
            # 5. CREATE ORIGINAL BATCH
            # =================================

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            # =================================
            # 6. CREATE ORIGINAL TRANSACTION
            # =================================

            original = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("2000.00"),
                payment_method="CASH",
                collection_date=original_date,
                created_by=owner.id,
            )

            db.add(original)
            db.flush()

            original_id = original.id

            # =================================
            # 7. PREPARE DAILY STATUSES
            # =================================

            original_status = DailyAccountStatus(
                loan_cycle_id=cycle.id,
                collection_date=original_date,
                status="COLLECTED",
                created_by=owner.id,
            )

            leave_status = DailyAccountStatus(
                loan_cycle_id=cycle.id,
                collection_date=replacement_date_1,
                status="LEAVE",
                leave_reason="Test leave",
                created_by=owner.id,
            )

            db.add_all([
                original_status,
                leave_status,
            ])

            db.flush()

            original_status_id = original_status.id
            leave_status_id = leave_status.id

            print("[PASS] Original payment and daily statuses prepared.")

            # Preserve test fixtures outside the savepoint
            # used by expected service failures.

            db.commit()

            print("[INFO] Test fixtures committed to outer transaction.")

            # =================================
            # 8. CORRECTION WITHOUT LEAVE CONFIRMATION
            # =================================

            try:

                correct_collection_transaction(
                    db,
                    transaction_id=original_id,
                    correction_data=CollectionCorrectionCreate(
                        amount=Decimal("3000.00"),
                        payment_method="UPI",
                        collection_date=replacement_date_1,
                        reason="Correct payment amount and date",
                    ),
                    corrected_by=owner.id,
                )

                raise AssertionError(
                    "Correction should require LEAVE confirmation."
                )

            except ValueError as exc:

                assert "LEAVE" in str(exc)

                print("[PASS] LEAVE override requires confirmation.")

            # =================================
            # 9. CONFIRMED CORRECTION
            # =================================

            correction_1 = correct_collection_transaction(
                db,
                transaction_id=original_id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("3000.00"),
                    payment_method="UPI",
                    collection_date=replacement_date_1,
                    reason="Correct payment amount and date",
                    confirm_leave_override=True,
                ),
                corrected_by=owner.id,
            )

            assert correction_1 is not None

            replacement_1_id = (
                correction_1.replacement_transaction_id
            )

            replacement_1 = db.get(
                CollectionTransaction,
                replacement_1_id,
            )

            assert replacement_1 is not None
            assert replacement_1.amount == Decimal("3000.00")
            assert replacement_1.payment_method == "UPI"
            assert replacement_1.collection_date == replacement_date_1

            print("[PASS] Replacement transaction created.")

            # =================================
            # 10. VERIFY ORIGINAL PRESERVATION
            # =================================

            original = db.get(
                CollectionTransaction,
                original_id,
            )

            assert original.amount == Decimal("2000.00")
            assert original.payment_method == "CASH"
            assert original.collection_date == original_date

            print("[PASS] Original transaction remains unchanged.")

            # =================================
            # 11. VERIFY ORIGINAL DATE UNMARKED
            # =================================

            old_status = db.get(
                DailyAccountStatus,
                original_status_id,
            )

            assert old_status is None

            old_status_audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.record_id == original_status_id,
                    AuditLog.action == "STATUS_REMOVED_BY_CORRECTION",
                )
            )

            assert old_status_audit is not None
            assert old_status_audit.old_values["status"] == "COLLECTED"
            assert old_status_audit.new_values["status"] == "UNMARKED"

            print(
                "[PASS] Original date returned to Unmarked "
                "with audit history."
            )

            # =================================
            # 12. VERIFY LEAVE OVERRIDE
            # =================================

            updated_leave = db.get(
                DailyAccountStatus,
                leave_status_id,
            )

            assert updated_leave is not None
            assert updated_leave.status == "COLLECTED"
            assert updated_leave.leave_reason is None

            leave_audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.record_id == leave_status_id,
                    AuditLog.action == "LEAVE_OVERRIDE_CORRECTION",
                )
            )

            assert leave_audit is not None
            assert leave_audit.old_values["status"] == "LEAVE"
            assert leave_audit.old_values["leave_reason"] == "Test leave"

            print(
                "[PASS] LEAVE overridden and original details audited."
            )

            # =================================
            # 13. VERIFY FINANCIAL TOTAL
            # =================================

            total = get_effective_total_collected(
                db,
                cycle.id,
            )

            assert total == Decimal("3000.00")

            outstanding = (
                cycle.principal_amount - total
            ).quantize(Decimal("0.01"))

            assert outstanding == Decimal("97000.00")

            print("[PASS] Effective total = ₹3,000.")
            print("[PASS] Outstanding = ₹97,000.")

            # =================================
            # 14. SECOND-GENERATION CORRECTION
            # =================================

            correction_2 = correct_collection_transaction(
                db,
                transaction_id=replacement_1_id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("4000.00"),
                    payment_method="CASH",
                    collection_date=replacement_date_2,
                    reason="Second-generation correction",
                ),
                corrected_by=owner.id,
            )

            replacement_2_id = (
                correction_2.replacement_transaction_id
            )

            replacement_2 = db.get(
                CollectionTransaction,
                replacement_2_id,
            )

            assert replacement_2 is not None
            assert replacement_2.amount == Decimal("4000.00")
            assert replacement_2.collection_date == replacement_date_2

            print("[PASS] Second-generation correction created.")

            # =================================
            # 15. VERIFY CORRECTION CHAIN
            # =================================

            correction_records = db.scalars(
                select(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.original_transaction_id.in_(
                        [original_id, replacement_1_id]
                    )
                )
            ).all()

            assert len(correction_records) == 2

            total = get_effective_total_collected(
                db,
                cycle.id,
            )

            assert total == Decimal("4000.00")

            print("[PASS] T1 -> T2 -> T3 correction chain verified.")
            print("[PASS] Only latest replacement contributes to total.")

            # =================================
            # 16. VERIFY SECOND DATE UNMARKED
            # =================================

            replacement_1_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle.id,
                    DailyAccountStatus.collection_date
                    == replacement_date_1,
                )
            )

            assert replacement_1_status is None

            print(
                "[PASS] Superseded replacement date "
                "returned to Unmarked."
            )

            # =================================
            # 17. REJECT CORRECTING SUPERSEDED T1
            # =================================

            try:

                correct_collection_transaction(
                    db,
                    transaction_id=original_id,
                    correction_data=CollectionCorrectionCreate(
                        amount=Decimal("5000.00"),
                        payment_method="UPI",
                        collection_date=replacement_date_2,
                        reason="Invalid correction attempt",
                    ),
                    corrected_by=owner.id,
                )

                raise AssertionError(
                    "Superseded transaction should not be correctable."
                )

            except ValueError as exc:

                assert "already been corrected" in str(exc)

                print(
                    "[PASS] Superseded transaction correction rejected."
                )

            # =================================
            # 18. REJECT OVERPAYMENT
            # =================================

            transaction_count_before = db.scalar(
                select(func.count(CollectionTransaction.id))
            )

            correction_count_before = db.scalar(
                select(func.count(CollectionTransactionCorrection.id))
            )

            try:

                correct_collection_transaction(
                    db,
                    transaction_id=replacement_2_id,
                    correction_data=CollectionCorrectionCreate(
                        amount=Decimal("101000.00"),
                        payment_method="UPI",
                        collection_date=replacement_date_2,
                        reason="Overpayment test",
                    ),
                    corrected_by=owner.id,
                )

                raise AssertionError(
                    "Overpayment correction should be rejected."
                )

            except ValueError as exc:

                assert "exceeds" in str(exc)

                print("[PASS] Overpayment correction rejected.")

            transaction_count_after = db.scalar(
                select(func.count(CollectionTransaction.id))
            )

            correction_count_after = db.scalar(
                select(func.count(CollectionTransactionCorrection.id))
            )

            assert transaction_count_before == transaction_count_after
            assert correction_count_before == correction_count_after

            print(
                "[PASS] Failed correction created no financial records."
            )

            # =================================
            # 19. VERIFY FINAL FINANCIAL STATE
            # =================================

            final_total = get_effective_total_collected(
                db,
                cycle.id,
            )

            assert final_total == Decimal("4000.00")

            final_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle.id,
                    DailyAccountStatus.collection_date
                    == replacement_date_2,
                )
            )

            assert final_status is not None
            assert final_status.status == "COLLECTED"

            print("[PASS] Final effective total remains ₹4,000.")
            print("[PASS] Latest replacement date is COLLECTED.")

            print(
                "\nALL COLLECTION CORRECTION SERVICE TESTS PASSED."
            )

        finally:

            db.close()
            outer_transaction.rollback()

            print(
                "\n[INFO] Correction test transaction rolled back."
            )

    print("\n====================================")
    print(" COLLECTION CORRECTION TESTS COMPLETED")
    print("====================================")

def test_collection_correction_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    customer_id = None
    account_id = None
    original_transaction_id = None

    print("\n====================================")
    print(" COLLECTION CORRECTION API TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create test customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Correction API Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary correction API test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create Account and LoanCycle
            # ---------------------------------

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer_id,
                    assignment_method="AUTO",
                    initial_loan={
                        **make_initial_loan_payload(),
                        "disbursement_date": (
                            date.today() - timedelta(days=2)
                        ).isoformat(),
                    },
                ),
                owner.id,
            )

            account_id = account.id

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None

            daily_amount = Decimal(
                str(cycle.daily_collection_amount)
            )

            principal_amount = Decimal(
                str(cycle.principal_amount)
            )

            print("[PASS] Account and active LoanCycle created.")

            # ---------------------------------
            # 4. Create original payment
            # ---------------------------------

            original_date = date.today() - timedelta(days=1)
            replacement_date = date.today()

            original_batch = CollectionBatch(
                customer_id=customer_id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(original_batch)
            db.flush()

            original_transaction = CollectionTransaction(
                batch_id=original_batch.id,
                loan_cycle_id=cycle.id,
                amount=daily_amount,
                payment_method="CASH",
                collection_date=original_date,
                created_by=owner.id,
            )

            db.add(original_transaction)
            db.flush()

            original_transaction_id = original_transaction.id

            # ---------------------------------
            # 5. Prepare daily statuses
            # ---------------------------------

            original_status = DailyAccountStatus(
                loan_cycle_id=cycle.id,
                collection_date=original_date,
                status="COLLECTED",
                created_by=owner.id,
            )

            replacement_status = DailyAccountStatus(
                loan_cycle_id=cycle.id,
                collection_date=replacement_date,
                status="LEAVE",
                leave_reason="Correction API test leave",
                created_by=owner.id,
            )

            db.add_all([
                original_status,
                replacement_status,
            ])

            db.flush()

            print("[PASS] Original payment and daily statuses prepared.")

            # Preserve fixtures across expected API failures.
            db.commit()

            print("[INFO] Test fixtures committed to outer transaction.")

            # ---------------------------------
            # 6. Database record count helper
            # ---------------------------------

            def get_record_counts():

                return {
                    "transactions": db.scalar(
                        select(func.count()).select_from(
                            CollectionTransaction
                        )
                    ),

                    "corrections": db.scalar(
                        select(func.count()).select_from(
                            CollectionTransactionCorrection
                        )
                    ),

                    "batches": db.scalar(
                        select(func.count()).select_from(
                            CollectionBatch
                        )
                    ),

                    "statuses": db.scalar(
                        select(func.count()).select_from(
                            DailyAccountStatus
                        )
                    ),
                }

            # ---------------------------------
            # 7. Override dependencies
            # ---------------------------------

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                endpoint = (
                    f"/api/collections/transactions/"
                    f"{original_transaction_id}/correction"
                )

                payload = {
                    "amount": str(daily_amount * 2),
                    "payment_method": "UPI",
                    "collection_date": replacement_date.isoformat(),
                    "reason": "Correcting incorrectly recorded payment",
                    "confirm_leave_override": False,
                }

                # =================================
                # TEST 1: AUTHENTICATION
                # =================================

                response = client.post(
                    endpoint,
                    json=payload,
                )

                assert response.status_code == 401, response.text

                print("[PASS] Unauthenticated correction rejected.")

                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # =================================
                # TEST 2: LEAVE OVERRIDE REQUIRED
                # =================================

                before_counts = get_record_counts()

                response = client.post(
                    endpoint,
                    json=payload,
                )

                assert response.status_code == 409, response.text

                after_counts = get_record_counts()

                assert before_counts == after_counts

                print("[PASS] LEAVE override requires confirmation.")
                print("[PASS] Failed override created no records.")

                # =================================
                # TEST 3: VALID CORRECTION
                # =================================

                confirmed_payload = {
                    **payload,
                    "confirm_leave_override": True,
                }

                response = client.post(
                    endpoint,
                    json=confirmed_payload,
                )

                assert response.status_code == 201, response.text

                correction_result = response.json()

                correction_id = correction_result["id"]

                replacement_transaction_id = (
                    correction_result["replacement_transaction_id"]
                )

                assert (
                    correction_result["original_transaction_id"]
                    == str(original_transaction_id)
                )

                assert (
                    correction_result["reason"]
                    == confirmed_payload["reason"]
                )

                print("[PASS] Payment correction API returns 201.")
                print("[PASS] Correction relationship returned correctly.")

                # =================================
                # TEST 4: ORIGINAL PRESERVED
                # =================================

                original_after = db.get(
                    CollectionTransaction,
                    original_transaction_id,
                )

                assert original_after is not None
                assert original_after.amount == daily_amount
                assert original_after.payment_method == "CASH"
                assert original_after.collection_date == original_date

                print("[PASS] Original transaction remains unchanged.")

                # =================================
                # TEST 5: REPLACEMENT TRANSACTION
                # =================================

                replacement_transaction = db.get(
                    CollectionTransaction,
                    UUID(replacement_transaction_id),
                )

                assert replacement_transaction is not None

                assert (
                    replacement_transaction.amount
                    == daily_amount * 2
                )

                assert replacement_transaction.payment_method == "UPI"
                assert (
                    replacement_transaction.collection_date
                    == replacement_date
                )

                print("[PASS] Replacement transaction verified.")

                # =================================
                # TEST 6: CORRECTION RECORD
                # =================================

                correction_record = db.get(
                    CollectionTransactionCorrection,
                    UUID(correction_id),
                )

                assert correction_record is not None

                assert (
                    correction_record.original_transaction_id
                    == original_transaction_id
                )

                assert (
                    correction_record.replacement_transaction_id
                    == UUID(replacement_transaction_id)
                )

                assert correction_record.corrected_by == owner.id

                print("[PASS] Correction relationship persisted.")

                # =================================
                # TEST 7: DAILY STATUS RECONCILIATION
                # =================================

                old_status = db.scalar(
                    select(DailyAccountStatus).where(
                        DailyAccountStatus.loan_cycle_id == cycle.id,
                        DailyAccountStatus.collection_date == original_date,
                    )
                )

                assert old_status is None

                new_status = db.scalar(
                    select(DailyAccountStatus).where(
                        DailyAccountStatus.loan_cycle_id == cycle.id,
                        DailyAccountStatus.collection_date == replacement_date,
                    )
                )

                assert new_status is not None
                assert new_status.status == "COLLECTED"

                print("[PASS] Original date returned to Unmarked.")
                print("[PASS] Replacement date marked COLLECTED.")

                # =================================
                # TEST 8: EFFECTIVE FINANCIAL TOTAL
                # =================================

                effective_total = get_effective_total_collected(
                    db,
                    cycle.id,
                )

                assert effective_total == daily_amount * 2

                print("[PASS] Effective collection total verified.")

                # =================================
                # TEST 9: SECOND-GENERATION CORRECTION
                # =================================

                second_payload = {
                    "amount": str(daily_amount * 3),
                    "payment_method": "CASH",
                    "collection_date": replacement_date.isoformat(),
                    "reason": "Second correction for API chain test",
                    "confirm_leave_override": False,
                }

                second_endpoint = (
                    f"/api/collections/transactions/"
                    f"{replacement_transaction_id}/correction"
                )

                response = client.post(
                    second_endpoint,
                    json=second_payload,
                )

                assert response.status_code == 201, response.text

                second_result = response.json()

                second_replacement_id = (
                    second_result["replacement_transaction_id"]
                )

                assert (
                    second_result["original_transaction_id"]
                    == replacement_transaction_id
                )

                print("[PASS] Second-generation correction created.")

                # =================================
                # TEST 10: CORRECTION CHAIN
                # =================================

                first_link = db.scalar(
                    select(CollectionTransactionCorrection).where(
                        CollectionTransactionCorrection.original_transaction_id
                        == original_transaction_id
                    )
                )

                second_link = db.scalar(
                    select(CollectionTransactionCorrection).where(
                        CollectionTransactionCorrection.original_transaction_id
                        == UUID(replacement_transaction_id)
                    )
                )

                assert first_link is not None
                assert second_link is not None

                assert (
                    first_link.replacement_transaction_id
                    == UUID(replacement_transaction_id)
                )

                assert (
                    second_link.replacement_transaction_id
                    == UUID(second_replacement_id)
                )

                print("[PASS] T1 -> T2 -> T3 correction chain verified.")

                # =================================
                # TEST 11: LATEST EFFECTIVE TOTAL
                # =================================

                effective_total = get_effective_total_collected(
                    db,
                    cycle.id,
                )

                assert effective_total == daily_amount * 3

                print("[PASS] Only latest replacement contributes.")

                # =================================
                # TEST 12: SUPERSEDED TRANSACTION
                # =================================

                before_counts = get_record_counts()

                response = client.post(
                    endpoint,
                    json={
                        **payload,
                        "confirm_leave_override": True,
                    },
                )

                assert response.status_code == 409, response.text

                after_counts = get_record_counts()

                assert before_counts == after_counts

                print("[PASS] Superseded transaction correction rejected.")

                # =================================
                # TEST 13: UNKNOWN TRANSACTION
                # =================================

                response = client.post(
                    (
                        "/api/collections/transactions/"
                        f"{uuid.uuid4()}/correction"
                    ),
                    json={
                        **payload,
                        "confirm_leave_override": True,
                    },
                )

                assert response.status_code == 404, response.text

                print("[PASS] Unknown transaction returns 404.")

                # =================================
                # TEST 14: INVALID AMOUNT
                # =================================

                invalid_payload = {
                    **second_payload,
                    "amount": "0.00",
                }

                response = client.post(
                    (
                        "/api/collections/transactions/"
                        f"{second_replacement_id}/correction"
                    ),
                    json=invalid_payload,
                )

                assert response.status_code == 422, response.text

                print("[PASS] Zero correction amount rejected.")

                # =================================
                # TEST 15: INVALID REASON
                # =================================

                invalid_payload = {
                    **second_payload,
                    "reason": "   ",
                }

                response = client.post(
                    (
                        "/api/collections/transactions/"
                        f"{second_replacement_id}/correction"
                    ),
                    json=invalid_payload,
                )

                assert response.status_code == 422, response.text

                print("[PASS] Blank correction reason rejected.")

                # =================================
                # TEST 16: OVERPAYMENT
                # =================================

                overpayment = (
                    principal_amount + daily_amount
                ).quantize(Decimal("0.01"))

                overpayment_payload = {
                    **second_payload,
                    "amount": str(overpayment),
                }

                before_counts = get_record_counts()

                response = client.post(
                    (
                        "/api/collections/transactions/"
                        f"{second_replacement_id}/correction"
                    ),
                    json=overpayment_payload,
                )

                assert response.status_code == 409, response.text

                after_counts = get_record_counts()

                assert before_counts == after_counts

                print("[PASS] Overpayment correction rejected.")
                print("[PASS] Failed correction created no records.")

                # =================================
                # TEST 17: FINAL FINANCIAL TOTAL
                # =================================

                final_total = get_effective_total_collected(
                    db,
                    cycle.id,
                )

                assert final_total == daily_amount * 3

                print("[PASS] Final effective collection total verified.")

            print("\nALL COLLECTION CORRECTION API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Correction API test transaction rolled back.")

    # ---------------------------------
    # 8. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        assert verification_db.get(
            Account,
            account_id,
        ) is None

        assert verification_db.get(
            Customer,
            customer_id,
        ) is None

        print("[PASS] Correction API test Account cleaned up.")
        print("[PASS] Correction API test Customer cleaned up.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" COLLECTION CORRECTION API TESTS COMPLETED")
    print("====================================")

def test_closed_cycle_collection_correction():
    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine

    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog
    from app.models.closure import Closure

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import CollectionCorrectionCreate

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.loan_cycle_service import process_account_closure
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )

    print("\n====================================")
    print(" CLOSED CYCLE CORRECTION TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # =================================
            # 1. FIND ACTIVE OWNER
            # =================================

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # =================================
            # 2. CREATE CUSTOMER
            # =================================

            mobile = (
                "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Closed Cycle Correction Test",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )

            print("[PASS] Test customer created.")

            # =================================
            # 3. CREATE ACCOUNT AND LOAN CYCLE
            # =================================

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000.00"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=(
                            date.today() - timedelta(days=5)
                        ),
                    ),
                ),
                owner.id,
            )

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None

            assert Decimal(
                str(cycle.daily_collection_amount)
            ) == Decimal("1000.00")

            print("[PASS] Account and LoanCycle created.")
            print("[PASS] Daily collection = ₹1,000.")

            # =================================
            # 4. CREATE FULL REPAYMENT
            # =================================

            original_date = date.today() - timedelta(days=3)

            replacement_date_1 = date.today() - timedelta(days=2)

            replacement_date_2 = date.today() - timedelta(days=1)

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            original = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("100000.00"),
                payment_method="CASH",
                collection_date=original_date,
                created_by=owner.id,
            )

            db.add(original)
            db.flush()

            original_id = original.id

            total = get_effective_total_collected(
                db,
                cycle.id,
            )

            assert total == Decimal("100000.00")

            print("[PASS] Original full repayment recorded.")
            print("[PASS] Outstanding principal = ₹0.")

            # =================================
            # 5. PERMANENTLY CLOSE ACCOUNT
            # =================================

            process_account_closure(
                db=db,
                account_id=account.id,
                closure_type="COMPLETELY_CLOSED",
                modified_by=owner.id,
                notes="Closed cycle correction integration test.",
            )

            db.refresh(account)
            db.refresh(cycle)

            assert account.status == "CLOSED"
            assert cycle.status == "CLOSED"

            closure = db.scalar(
                select(Closure).where(
                    Closure.loan_cycle_id == cycle.id
                )
            )

            assert closure is not None
            assert closure.closure_type == "COMPLETELY_CLOSED"

            print("[PASS] Account permanently CLOSED.")
            print("[PASS] LoanCycle CLOSED.")
            print("[PASS] Permanent closure record verified.")

            # =================================
            # 6. FIRST CORRECTION
            # =================================

            first_correction = correct_collection_transaction(
                db,
                transaction_id=original_id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("99000.00"),
                    payment_method="UPI",
                    collection_date=replacement_date_1,
                    reason="First closed-cycle correction test.",
                ),
                corrected_by=owner.id,
            )

            first_replacement_id = (
                first_correction.replacement_transaction_id
            )

            db.refresh(account)
            db.refresh(cycle)

            assert account.status == "CLOSED"
            assert cycle.status == "CLOSED"

            print("[PASS] First correction accepted on CLOSED LoanCycle.")
            print("[PASS] Account remains CLOSED.")
            print("[PASS] LoanCycle remains CLOSED.")

            # =================================
            # 7. VERIFY FIRST FINANCIAL STATE
            # =================================

            total = get_effective_total_collected(
                db,
                cycle.id,
            )

            outstanding = (
                Decimal("100000.00") - total
            )

            assert total == Decimal("99000.00")
            assert outstanding == Decimal("1000.00")

            print("[PASS] First effective total = ₹99,000.")
            print("[PASS] First outstanding = ₹1,000.")

            # =================================
            # 8. VERIFY FIRST CLOSED-CYCLE AUDIT
            # =================================

            first_audits = db.scalars(
                select(AuditLog).where(
                    AuditLog.record_type == "LOAN_CYCLE",
                    AuditLog.record_id == cycle.id,
                    AuditLog.action == "CLOSED_CYCLE_REVIEW",
                )
            ).all()

            assert len(first_audits) == 1

            first_audit = first_audits[0]

            assert (
                first_audit.old_values["outstanding"]
                == "0.00"
            )

            assert (
                first_audit.new_values["outstanding"]
                == "1000.00"
            )

            assert (
                first_audit.new_values["review_required"]
                is True
            )

            print("[PASS] First CLOSED_CYCLE_REVIEW audit created.")
            print("[PASS] Previous outstanding = ₹0.")
            print("[PASS] New outstanding = ₹1,000.")

            # =================================
            # 9. SECOND CORRECTION
            # =================================

            second_correction = correct_collection_transaction(
                db,
                transaction_id=first_replacement_id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("98000.00"),
                    payment_method="CASH",
                    collection_date=replacement_date_2,
                    reason="Second closed-cycle correction test.",
                ),
                corrected_by=owner.id,
            )

            second_replacement_id = (
                second_correction.replacement_transaction_id
            )

            db.refresh(account)
            db.refresh(cycle)

            assert account.status == "CLOSED"
            assert cycle.status == "CLOSED"

            print("[PASS] Second-generation correction accepted.")
            print("[PASS] Account remains CLOSED after second correction.")
            print("[PASS] LoanCycle remains CLOSED after second correction.")

            # =================================
            # 10. VERIFY SECOND FINANCIAL STATE
            # =================================

            total = get_effective_total_collected(
                db,
                cycle.id,
            )

            outstanding = (
                Decimal("100000.00") - total
            )

            assert total == Decimal("98000.00")
            assert outstanding == Decimal("2000.00")

            print("[PASS] Second effective total = ₹98,000.")
            print("[PASS] Second outstanding = ₹2,000.")

            # =================================
            # 11. VERIFY ORIGINAL AND REPLACEMENTS
            # =================================

            db.refresh(original)

            first_replacement = db.get(
                CollectionTransaction,
                first_replacement_id,
            )

            second_replacement = db.get(
                CollectionTransaction,
                second_replacement_id,
            )

            assert original.amount == Decimal("100000.00")
            assert first_replacement is not None
            assert first_replacement.amount == Decimal("99000.00")
            assert second_replacement is not None
            assert second_replacement.amount == Decimal("98000.00")

            print("[PASS] Original transaction remains unchanged.")
            print("[PASS] First replacement remains unchanged.")
            print("[PASS] Latest replacement verified.")

            # =================================
            # 12. VERIFY CORRECTION CHAIN
            # =================================

            first_link = db.scalar(
                select(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.original_transaction_id
                    == original_id
                )
            )

            second_link = db.scalar(
                select(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.original_transaction_id
                    == first_replacement_id
                )
            )

            assert first_link is not None
            assert second_link is not None

            assert (
                first_link.replacement_transaction_id
                == first_replacement_id
            )

            assert (
                second_link.replacement_transaction_id
                == second_replacement_id
            )

            print("[PASS] Closed-cycle correction chain verified.")

            # =================================
            # 13. VERIFY CONSECUTIVE AUDIT VALUES
            # =================================

            review_audits = db.scalars(
                select(AuditLog).where(
                    AuditLog.record_type == "LOAN_CYCLE",
                    AuditLog.record_id == cycle.id,
                    AuditLog.action == "CLOSED_CYCLE_REVIEW",
                )
            ).all()

            assert len(review_audits) == 2

            audit_transitions = {
                (
                    audit.old_values["outstanding"],
                    audit.new_values["outstanding"],
                )
                for audit in review_audits
            }

            assert audit_transitions == {
                ("0.00", "1000.00"),
                ("1000.00", "2000.00"),
            }

            print("[PASS] Two CLOSED_CYCLE_REVIEW audits verified.")
            print("[PASS] First audit: ₹0 → ₹1,000.")
            print("[PASS] Second audit: ₹1,000 → ₹2,000.")

            # =================================
            # 14. VERIFY DAILY STATUS RECONCILIATION
            # =================================

            old_replacement_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle.id,
                    DailyAccountStatus.collection_date
                    == replacement_date_1,
                )
            )

            latest_replacement_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle.id,
                    DailyAccountStatus.collection_date
                    == replacement_date_2,
                )
            )

            assert old_replacement_status is None

            assert latest_replacement_status is not None
            assert latest_replacement_status.status == "COLLECTED"

            print("[PASS] Superseded replacement date returned to Unmarked.")
            print("[PASS] Latest replacement date remains COLLECTED.")

            # =================================
            # 15. FINAL STATUS AND BALANCE
            # =================================

            db.refresh(account)
            db.refresh(cycle)

            assert account.status == "CLOSED"
            assert cycle.status == "CLOSED"

            assert total == Decimal("98000.00")
            assert outstanding == Decimal("2000.00")

            print("[PASS] Final Account status = CLOSED.")
            print("[PASS] Final LoanCycle status = CLOSED.")
            print("[PASS] Final outstanding = ₹2,000.")

            print(
                "\nALL CLOSED CYCLE CORRECTION TESTS PASSED."
            )

        finally:

            db.close()
            outer_transaction.rollback()

            print(
                "\n[INFO] Closed-cycle correction test transaction rolled back."
            )

    print("\n====================================")
    print(" CLOSED CYCLE CORRECTION TEST COMPLETED")
    print("====================================")

def test_collection_history_service():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine

    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account

    from app.services.collection_history_service import (
        get_account_collection_history,
        get_customer_collection_history,
    )

    print("\n====================================")
    print(" COLLECTION HISTORY SERVICE TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Collection History Test",
                    mobile_number=(
                        "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )

            account_1 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=date.today() - timedelta(days=10),
                    ),
                ),
                owner.id,
            )

            account_2 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=date.today() - timedelta(days=10),
                    ),
                ),
                owner.id,
            )

            cycle_1 = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_1.id
                )
            )

            cycle_2 = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_2.id
                )
            )

            assert cycle_1 is not None
            assert cycle_2 is not None

            print("[PASS] Customer and two accounts created.")

            # ---------------------------------
            # CREATE THREE TRANSACTIONS
            # ---------------------------------

            payment_dates = [
                date.today() - timedelta(days=3),
                date.today() - timedelta(days=2),
                date.today() - timedelta(days=1),
            ]

            batch_1 = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            batch_2 = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            batch_3 = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            db.add_all([batch_1, batch_2, batch_3])
            db.flush()

            original = CollectionTransaction(
                batch_id=batch_1.id,
                loan_cycle_id=cycle_1.id,
                amount=Decimal("1000"),
                payment_method="CASH",
                collection_date=payment_dates[0],
                created_by=owner.id,
            )

            replacement_1 = CollectionTransaction(
                batch_id=batch_2.id,
                loan_cycle_id=cycle_1.id,
                amount=Decimal("2000"),
                payment_method="UPI",
                collection_date=payment_dates[1],
                created_by=owner.id,
            )

            replacement_2 = CollectionTransaction(
                batch_id=batch_3.id,
                loan_cycle_id=cycle_1.id,
                amount=Decimal("3000"),
                payment_method="CASH",
                collection_date=payment_dates[2],
                created_by=owner.id,
            )

            db.add_all([
                original,
                replacement_1,
                replacement_2,
            ])

            db.flush()

            # ---------------------------------
            # CORRECTION CHAIN
            # ---------------------------------

            correction_1 = CollectionTransactionCorrection(
                original_transaction_id=original.id,
                replacement_transaction_id=replacement_1.id,
                reason="First correction",
                corrected_by=owner.id,
            )

            correction_2 = CollectionTransactionCorrection(
                original_transaction_id=replacement_1.id,
                replacement_transaction_id=replacement_2.id,
                reason="Second correction",
                corrected_by=owner.id,
            )

            db.add_all([correction_1, correction_2])

            # Payment on second account
            second_account_batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            db.add(second_account_batch)
            db.flush()

            second_account_payment = CollectionTransaction(
                batch_id=second_account_batch.id,
                loan_cycle_id=cycle_2.id,
                amount=Decimal("1000"),
                payment_method="UPI",
                collection_date=payment_dates[2],
                created_by=owner.id,
            )

            db.add(second_account_payment)
            db.flush()

            # ---------------------------------
            # ACCOUNT HISTORY
            # ---------------------------------

            account_history = get_account_collection_history(
                db,
                account_1.id,
            )

            assert account_history["total_count"] == 3

            history_by_id = {
                item["transaction_id"]: item
                for item in account_history["items"]
            }

            assert (
                history_by_id[original.id]["correction_status"]
                == "SUPERSEDED"
            )

            assert (
                history_by_id[replacement_1.id]["correction_status"]
                == "SUPERSEDED"
            )

            assert (
                history_by_id[replacement_2.id]["correction_status"]
                == "EFFECTIVE"
            )

            assert (
                history_by_id[original.id]["correction_as_original"]
                ["replacement_transaction_id"]
                == replacement_1.id
            )

            assert (
                history_by_id[replacement_1.id]["correction_as_original"]
                ["replacement_transaction_id"]
                == replacement_2.id
            )

            print("[PASS] Account history returns all transactions.")
            print("[PASS] Original transaction marked SUPERSEDED.")
            print("[PASS] Intermediate replacement marked SUPERSEDED.")
            print("[PASS] Latest replacement marked EFFECTIVE.")
            print("[PASS] Correction chain relationships verified.")

            # ---------------------------------
            # CUSTOMER HISTORY
            # ---------------------------------

            customer_history = get_customer_collection_history(
                db,
                customer.id,
            )

            assert customer_history["total_count"] == 4

            print("[PASS] Customer history includes both accounts.")

            # ---------------------------------
            # PAYMENT METHOD FILTER
            # ---------------------------------

            upi_history = get_customer_collection_history(
                db,
                customer.id,
                payment_method="UPI",
            )

            assert upi_history["total_count"] == 2

            assert all(
                item["payment_method"] == "UPI"
                for item in upi_history["items"]
            )

            print("[PASS] UPI filter verified.")

            # ---------------------------------
            # DATE FILTER
            # ---------------------------------

            date_history = get_customer_collection_history(
                db,
                customer.id,
                from_date=payment_dates[1],
                to_date=payment_dates[2],
            )

            assert date_history["total_count"] == 3

            print("[PASS] Date-range filter verified.")

            # ---------------------------------
            # PAGINATION
            # ---------------------------------

            paginated_history = get_customer_collection_history(
                db,
                customer.id,
                limit=2,
                offset=0,
            )

            assert paginated_history["total_count"] == 4
            assert len(paginated_history["items"]) == 2

            print("[PASS] Pagination verified.")

            # ---------------------------------
            # EMPTY HISTORY
            # ---------------------------------

            empty_history = get_account_collection_history(
                db,
                account_1.id,
                from_date=date.today() + timedelta(days=1),
            ) if False else None

            # Use a valid past date range with no matching transactions.
            empty_history = get_account_collection_history(
                db,
                account_1.id,
                from_date=date.today() - timedelta(days=100),
                to_date=date.today() - timedelta(days=50),
            )

            assert empty_history["total_count"] == 0
            assert empty_history["items"] == []

            print("[PASS] Empty history response verified.")

            print("\nALL COLLECTION HISTORY SERVICE TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("[INFO] Test transaction rolled back.")

    print("\n====================================")
    print(" COLLECTION HISTORY SERVICE TEST COMPLETED")
    print("====================================")

def test_collection_history_api():

    from fastapi.testclient import TestClient

    from app.main import app
    from app.db.database import get_db
    from app.api.deps import get_current_owner

    from app.schemas.collection import CollectionCorrectionCreate
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )

    print("\n====================================")
    print(" COLLECTION HISTORY API TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None
            print("[PASS] Active owner found.")

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Collection History API Test",
                    mobile_number=(
                        "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan={
                        **make_initial_loan_payload(),
                        "disbursement_date": (
                            date.today() - timedelta(days=5)
                        ).isoformat(),
                    },
                ),
                owner.id,
            )

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id
                )
            )

            assert cycle is not None

            print("[PASS] Customer, account and LoanCycle created.")

            # ---------------------------------
            # CREATE ORIGINAL PAYMENT
            # ---------------------------------

            payment_date = date.today() - timedelta(days=2)

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            original = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal(str(cycle.daily_collection_amount)),
                payment_method="CASH",
                collection_date=payment_date,
                created_by=owner.id,
            )

            db.add(original)
            db.flush()

            original_id = original.id

            db.commit()

            print("[PASS] Original transaction created.")

            # ---------------------------------
            # DEPENDENCY OVERRIDES
            # ---------------------------------

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                account_endpoint = (
                    f"/api/collections/accounts/{account.id}/history"
                )

                customer_endpoint = (
                    f"/api/collections/customers/{customer.id}/history"
                )

                # TEST 1: AUTHENTICATION

                response = client.get(account_endpoint)

                assert response.status_code == 401, response.text

                print("[PASS] Unauthenticated history request rejected.")

                app.dependency_overrides[get_current_owner] = (
                    lambda: owner
                )

                # TEST 2: ACCOUNT HISTORY

                response = client.get(account_endpoint)

                assert response.status_code == 200, response.text

                result = response.json()

                assert result["total_count"] == 1
                assert len(result["items"]) == 1

                item = result["items"][0]

                assert item["transaction_id"] == str(original_id)
                assert item["amount"] == str(original.amount)
                assert item["payment_method"] == "CASH"
                assert item["correction_status"] == "EFFECTIVE"
                assert item["account_id"] == str(account.id)

                print("[PASS] Account history API returns transaction.")
                print("[PASS] Transaction details serialized correctly.")

                # TEST 3: CUSTOMER HISTORY

                response = client.get(customer_endpoint)

                assert response.status_code == 200, response.text

                result = response.json()

                assert result["total_count"] == 1
                assert result["items"][0]["transaction_id"] == str(original_id)

                print("[PASS] Customer history API verified.")

                # TEST 4: PAYMENT METHOD FILTER

                response = client.get(
                    customer_endpoint,
                    params={"payment_method": "UPI"},
                )

                assert response.status_code == 200, response.text
                assert response.json()["total_count"] == 0

                response = client.get(
                    customer_endpoint,
                    params={"payment_method": "CASH"},
                )

                assert response.status_code == 200, response.text
                assert response.json()["total_count"] == 1

                print("[PASS] Payment method filters verified.")

                # TEST 5: DATE FILTER

                response = client.get(
                    customer_endpoint,
                    params={
                        "from_date": (
                            date.today() - timedelta(days=1)
                        ).isoformat(),
                        "to_date": date.today().isoformat(),
                    },
                )

                assert response.status_code == 200, response.text
                assert response.json()["total_count"] == 0

                print("[PASS] Date-range filtering verified.")

                # TEST 6: PAGINATION

                response = client.get(
                    customer_endpoint,
                    params={"limit": 1, "offset": 0},
                )

                assert response.status_code == 200, response.text

                result = response.json()

                assert result["total_count"] == 1
                assert len(result["items"]) == 1
                assert result["limit"] == 1
                assert result["offset"] == 0

                print("[PASS] Pagination response verified.")

                # TEST 7: INVALID DATE RANGE

                response = client.get(
                    customer_endpoint,
                    params={
                        "from_date": date.today().isoformat(),
                        "to_date": (
                            date.today() - timedelta(days=1)
                        ).isoformat(),
                    },
                )

                assert response.status_code == 400, response.text

                print("[PASS] Invalid date range rejected.")

                # TEST 8: UNKNOWN ACCOUNT

                response = client.get(
                    f"/api/collections/accounts/{uuid.uuid4()}/history"
                )

                assert response.status_code == 404, response.text

                print("[PASS] Unknown account returns 404.")

                # TEST 9: UNKNOWN CUSTOMER

                response = client.get(
                    f"/api/collections/customers/{uuid.uuid4()}/history"
                )

                assert response.status_code == 404, response.text

                print("[PASS] Unknown customer returns 404.")

            print("\nALL COLLECTION HISTORY API TESTS PASSED.")

        finally:

            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(get_current_owner, None)

            db.close()
            outer_transaction.rollback()

            print("[INFO] API test transaction rolled back.")

    print("\n====================================")
    print(" COLLECTION HISTORY API TEST COMPLETED")
    print("====================================")


def test_unified_payment_and_leave_history():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.db.database import engine, get_db
    from app.main import app
    from app.api.deps import get_current_owner

    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_transaction import CollectionTransaction

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
        CollectionCorrectionCreate,
    )

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.collection_service import create_collection_batch
    from app.services.leave_service import mark_account_leave
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )
    from app.services.collection_history_service import (
        get_account_collection_history,
        get_customer_collection_history,
    )

    print("\n====================================")
    print(" UNIFIED PAYMENT & LEAVE HISTORY TESTS")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )
            assert owner is not None

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Unified History Test Customer",
                    mobile_number=(
                        "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )

            account_1 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=date.today() - timedelta(days=20),
                    ),
                ),
                owner.id,
            )

            account_2 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=date.today() - timedelta(days=20),
                    ),
                ),
                owner.id,
            )

            cycle_1 = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == account_1.id)
            )
            cycle_2 = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == account_2.id)
            )
            assert cycle_1 is not None
            assert cycle_2 is not None

            today = date.today()
            d_8 = today - timedelta(days=8)
            d_7 = today - timedelta(days=7)
            d_6 = today - timedelta(days=6)
            d_5 = today - timedelta(days=5)
            d_4 = today - timedelta(days=4)
            d_3 = today - timedelta(days=3)
            d_2 = today - timedelta(days=2)

            # 1 & 2 & 7. Current Leave (appears once in account & customer history)
            mark_account_leave(
                db,
                account_id=account_1.id,
                collection_date=d_8,
                marked_by=owner.id,
                reason="Medical rest",
            )

            acc1_only_leave = get_account_collection_history(db, account_1.id)
            assert acc1_only_leave["total_count"] == 1
            assert len(acc1_only_leave["items"]) == 1
            curr_leave_item = acc1_only_leave["items"][0]
            assert curr_leave_item["activity_type"] == "LEAVE"
            assert curr_leave_item["status"] == "LEAVE"
            assert curr_leave_item["leave_reason"] == "Medical rest"
            assert curr_leave_item["collection_date"] == d_8
            assert curr_leave_item["account_id"] == account_1.id
            assert curr_leave_item["account_number"] == account_1.account_number
            assert curr_leave_item["loan_cycle_id"] == cycle_1.id
            assert curr_leave_item["cycle_number"] == cycle_1.cycle_number
            assert curr_leave_item["created_by_name"] == owner.full_name

            cust_only_leave = get_customer_collection_history(db, customer.id)
            assert cust_only_leave["total_count"] == 1
            assert len(cust_only_leave["items"]) == 1
            print("[PASS] Current Leave appears once in account and customer history.")

            # 3. Normal Payment (account_2, d_6)
            normal_batch = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_6,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            assert len(normal_batch.transactions) == 1
            print("[PASS] Normal Payment created on account 2.")

            # 4. Leave overridden by normal collection (account_1, d_5)
            mark_account_leave(
                db,
                account_id=account_1.id,
                collection_date=d_5,
                marked_by=owner.id,
                reason="Village festival",
            )
            override_batch = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_5,
                    confirm_leave_override=True,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_1.id,
                            amount=Decimal("1000.00"),
                            payment_method="UPI",
                        )
                    ],
                ),
                owner.id,
            )
            assert len(override_batch.transactions) == 1

            # 5. Leave overridden through payment correction (account_2, d_4)
            mark_account_leave(
                db,
                account_id=account_2.id,
                collection_date=d_4,
                marked_by=owner.id,
                reason="Correction override leave",
            )
            acc2_orig_batch = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_7,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            q1 = acc2_orig_batch.transactions[0]
            correct_collection_transaction(
                db,
                transaction_id=q1.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("2000.00"),
                    payment_method="UPI",
                    collection_date=d_4,
                    reason="Moved onto leave date",
                    confirm_leave_override=True,
                ),
                corrected_by=owner.id,
            )

            # 8 & 13. Multiple historical Leave events on same date (account_1, d_3)
            #         plus T1 -> T2 -> T3 correction chain
            mark_account_leave(
                db,
                account_id=account_1.id,
                collection_date=d_3,
                marked_by=owner.id,
                reason="Travel",
            )
            chain_batch_1 = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_4,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_1.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            p1 = chain_batch_1.transactions[0]
            corr_1 = correct_collection_transaction(
                db,
                transaction_id=p1.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("2000.00"),
                    payment_method="UPI",
                    collection_date=d_3,
                    reason="Move to d_3 overriding leave",
                    confirm_leave_override=True,
                ),
                corrected_by=owner.id,
            )
            p2 = db.scalar(
                select(CollectionTransaction).where(
                    CollectionTransaction.id == corr_1.replacement_transaction_id
                )
            )
            assert p2 is not None
            corr_2 = correct_collection_transaction(
                db,
                transaction_id=p2.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("3000.00"),
                    payment_method="CASH",
                    collection_date=d_2,
                    reason="Final move to d_2",
                    confirm_leave_override=False,
                ),
                corrected_by=owner.id,
            )
            p3_id = corr_2.replacement_transaction_id

            # Mark Leave again on account_1 d_3 after STATUS_REMOVED_BY_CORRECTION
            mark_account_leave(
                db,
                account_id=account_1.id,
                collection_date=d_3,
                marked_by=owner.id,
                reason="Second leave same day",
            )

            # Inspect full customer history (total 12 items: 7 payments + 5 leaves)
            full_customer_history = get_customer_collection_history(
                db,
                customer.id,
                limit=100,
                offset=0,
            )
            items = full_customer_history["items"]
            assert full_customer_history["total_count"] == 12
            assert len(items) == 12

            leave_items = [
                item for item in items if item["activity_type"] == "LEAVE"
            ]
            payment_items = [
                item for item in items if item["activity_type"] == "PAYMENT"
            ]
            assert len(leave_items) == 5
            assert len(payment_items) == 7

            # Verify Leave classifications & preserved reasons
            acc1_d8_leaves = [
                item
                for item in leave_items
                if item["account_id"] == account_1.id
                and item["collection_date"] == d_8
            ]
            assert len(acc1_d8_leaves) == 1
            assert acc1_d8_leaves[0]["status"] == "LEAVE"
            assert acc1_d8_leaves[0]["leave_reason"] == "Medical rest"

            acc1_d5_leaves = [
                item
                for item in leave_items
                if item["account_id"] == account_1.id
                and item["collection_date"] == d_5
            ]
            assert len(acc1_d5_leaves) == 1
            assert acc1_d5_leaves[0]["status"] == "CORRECTED"
            assert acc1_d5_leaves[0]["leave_reason"] == "Village festival"

            acc2_d4_leaves = [
                item
                for item in leave_items
                if item["account_id"] == account_2.id
                and item["collection_date"] == d_4
            ]
            assert len(acc2_d4_leaves) == 1
            assert acc2_d4_leaves[0]["status"] == "CORRECTED"
            assert acc2_d4_leaves[0]["leave_reason"] == "Correction override leave"

            acc1_d3_leaves = [
                item
                for item in leave_items
                if item["account_id"] == account_1.id
                and item["collection_date"] == d_3
            ]
            assert len(acc1_d3_leaves) == 2
            d3_by_reason = {item["leave_reason"]: item for item in acc1_d3_leaves}
            assert d3_by_reason["Travel"]["status"] == "REMOVED"
            assert d3_by_reason["Second leave same day"]["status"] == "LEAVE"
            print("[PASS] Overridden, removed, active, and same-date multiple Leaves verified.")

            # Verify payment chain & backward-compatible payment fields
            payments_by_id = {item["transaction_id"]: item for item in payment_items}
            assert payments_by_id[p1.id]["correction_status"] == "SUPERSEDED"
            assert payments_by_id[p2.id]["correction_status"] == "SUPERSEDED"
            assert payments_by_id[p3_id]["correction_status"] == "EFFECTIVE"
            assert (
                payments_by_id[p1.id]["correction_as_original"]["replacement_transaction_id"]
                == p2.id
            )
            assert (
                payments_by_id[p2.id]["correction_as_original"]["replacement_transaction_id"]
                == p3_id
            )
            assert payments_by_id[normal_batch.transactions[0].id]["correction_status"] == "EFFECTIVE"
            print("[PASS] Payment correction chains and backward-compatible fields verified.")

            # 12. Global chronological ordering (collection_date DESC, recorded_at DESC, activity_id DESC)
            sort_keys = [
                (
                    item["collection_date"],
                    item["recorded_at"],
                    str(item["activity_id"]),
                )
                for item in items
            ]
            assert sort_keys == sorted(sort_keys, reverse=True)
            # Ensure interleaved (first item is d_2 PAYMENT, includes d_3 LEAVE & PAYMENT, d_8 LEAVE last)
            assert items[0]["activity_type"] == "PAYMENT"
            assert items[0]["collection_date"] == d_2
            assert items[-1]["activity_type"] == "LEAVE"
            assert items[-1]["collection_date"] == d_8
            print("[PASS] Global chronological ordering across Payment & Leave verified.")

            # 9. Date filters apply to both PAYMENT and LEAVE
            date_filtered = get_customer_collection_history(
                db,
                customer.id,
                from_date=d_5,
                to_date=d_3,
            )
            date_types = {item["activity_type"] for item in date_filtered["items"]}
            assert date_types == {"PAYMENT", "LEAVE"}
            assert all(
                d_5 <= item["collection_date"] <= d_3
                for item in date_filtered["items"]
            )
            assert date_filtered["total_count"] == len(date_filtered["items"])
            print("[PASS] Date filters apply across both Payment and Leave.")

            # 10. CASH and UPI filters exclude LEAVE
            cash_only = get_customer_collection_history(
                db, customer.id, payment_method="CASH"
            )
            assert cash_only["total_count"] == 4
            assert all(
                item["activity_type"] == "PAYMENT" and item["payment_method"] == "CASH"
                for item in cash_only["items"]
            )

            upi_only = get_customer_collection_history(
                db, customer.id, payment_method="UPI"
            )
            assert upi_only["total_count"] == 3
            assert all(
                item["activity_type"] == "PAYMENT" and item["payment_method"] == "UPI"
                for item in upi_only["items"]
            )
            print("[PASS] CASH/UPI filters exclude Leave records.")

            # 11. Combined pagination matches global slice-by-slice order
            page_1 = get_customer_collection_history(
                db, customer.id, limit=4, offset=0
            )
            page_2 = get_customer_collection_history(
                db, customer.id, limit=4, offset=4
            )
            page_3 = get_customer_collection_history(
                db, customer.id, limit=4, offset=8
            )
            assert page_1["total_count"] == 12
            assert page_2["total_count"] == 12
            assert page_3["total_count"] == 12
            combined_paged_ids = [
                item["activity_id"]
                for item in (
                    page_1["items"] + page_2["items"] + page_3["items"]
                )
            ]
            assert combined_paged_ids == [item["activity_id"] for item in items]
            print("[PASS] Combined Payment + Leave pagination verified.")

            # FastAPI response_model validation via TestClient
            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db
            app.dependency_overrides[get_current_owner] = lambda: owner

            with TestClient(app) as client:
                cust_resp = client.get(
                    f"/api/collections/customers/{customer.id}/history",
                    params={"limit": 25, "offset": 0},
                )
                assert cust_resp.status_code == 200, cust_resp.text
                cust_json = cust_resp.json()
                assert cust_json["total_count"] == 12
                assert len(cust_json["items"]) == 12

                leave_json_items = [
                    row for row in cust_json["items"] if row["activity_type"] == "LEAVE"
                ]
                assert len(leave_json_items) == 5
                assert all("amount" not in row for row in leave_json_items)
                assert all("batch_id" not in row for row in leave_json_items)

                acc1_resp = client.get(
                    f"/api/collections/accounts/{account_1.id}/history",
                    params={"limit": 25, "offset": 0},
                )
                assert acc1_resp.status_code == 200, acc1_resp.text
                acc1_json = acc1_resp.json()
                assert acc1_json["total_count"] == 8  # 4 payments + 4 leaves on account 1
                assert {row["activity_type"] for row in acc1_json["items"]} == {
                    "PAYMENT",
                    "LEAVE",
                }
            print("[PASS] FastAPI unified CollectionHistoryResponse validation verified.")

            print("\nALL UNIFIED PAYMENT & LEAVE HISTORY TESTS PASSED.")

        finally:
            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(get_current_owner, None)
            db.close()
            outer_transaction.rollback()
            print("[INFO] Unified history test transaction rolled back.")

    print("\n====================================")
    print(" UNIFIED HISTORY TEST COMPLETED")
    print("====================================")

# =========================================
# PHASE D: EXPIRED LOAN PROGRESS TEST
# =========================================

def test_expired_loan_progress():

    from datetime import timedelta

    customer_id = None
    account_id = None
    batch_id = None

    print("\n====================================")
    print(" EXPIRED LOAN PROGRESS TEST")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Expired Loan Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary Phase D test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create collection batch
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            batch_id = batch.id

            print("[PASS] Collection batch created.")

            # ---------------------------------
            # 4. Create an expired LoanCycle
            # ---------------------------------

            today = date.today()

            disbursement_date = today - timedelta(days=110)

            initial_loan = make_initial_loan_payload()

            initial_loan["disbursement_date"] = (
                disbursement_date.isoformat()
            )

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=initial_loan,
                ),
                owner.id,
            )

            account_id = account.id

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None
            assert cycle.duration_days == 100
            assert cycle.disbursement_date == disbursement_date

            print("[PASS] Expired LoanCycle created.")
            print("[PASS] Original duration = 100 days.")
            print("[PASS] Elapsed calendar days = 110.")

            # ---------------------------------
            # 5. Record partial collection
            # ---------------------------------

            transaction = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("1000.00"),
                payment_method="CASH",
                collection_date=today,
                created_by=owner.id,
            )

            db.add(transaction)
            db.flush()

            print("[PASS] Partial collection recorded.")

            # ---------------------------------
            # 6. Retrieve Account Details
            # ---------------------------------

            details = get_account_details(
                db,
                account.id,
            )

            assert details is not None

            summary = details.financial_summary

            assert summary is not None

            # ---------------------------------
            # 7. Verify expired-loan calculations
            # ---------------------------------

            assert summary.principal_amount == Decimal("100000.00")

            assert summary.total_collected == Decimal("1000.00")

            assert summary.outstanding_principal == Decimal("99000.00")

            assert summary.actual_remaining_days == 0

            assert summary.days_beyond_duration == 10

            assert summary.amount_wise_remaining_days == Decimal("99.00")

            assert summary.progress_difference_days == Decimal("99.00")

            assert summary.progress_status == "BEHIND"

            assert summary.actual_completion_date is None

            assert summary.actual_repayment_duration_days is None

            print("[PASS] Outstanding principal verified.")
            print("[PASS] Remaining calendar days clamped to zero.")
            print("[PASS] Days beyond duration = 10.")
            print("[PASS] Amount-wise remaining days verified.")
            print("[PASS] Progress difference verified.")
            print("[PASS] Expired unpaid loan classified as BEHIND.")
            print("[PASS] Incomplete repayment has no completion date.")

            print("\nALL EXPIRED LOAN PROGRESS TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Expired Loan test transaction rolled back.")

    # ---------------------------------
    # 8. Verify database cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        if account_id is not None:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

            remaining_cycles = verification_db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_id
                )
            ).all()

            assert len(remaining_cycles) == 0

        if customer_id is not None:

            assert verification_db.get(
                Customer,
                customer_id,
            ) is None

        if batch_id is not None:

            assert verification_db.get(
                CollectionBatch,
                batch_id,
            ) is None

            remaining_transactions = verification_db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.batch_id == batch_id
                )
            ).all()

            assert len(remaining_transactions) == 0

        print("[PASS] Expired Loan test database cleanup verified.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" EXPIRED LOAN PROGRESS TEST COMPLETED")
    print("====================================")

# =========================================
# PHASE D: ACTUAL REPAYMENT COMPLETION TEST
# =========================================

def test_actual_repayment_completion():

    from datetime import timedelta

    customer_id = None
    account_id = None
    batch_id = None
    transaction_ids = []

    print("\n====================================")
    print(" ACTUAL REPAYMENT COMPLETION TEST")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid.uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Repayment Completion Test Customer",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary Phase D test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create collection batch
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid.uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            batch_id = batch.id

            print("[PASS] Collection batch created.")

            # ---------------------------------
            # 4. Create LoanCycle
            # ---------------------------------

            today = date.today()

            disbursement_date = today - timedelta(days=10)
            first_payment_date = today - timedelta(days=3)
            completion_date = today - timedelta(days=2)

            initial_loan = make_initial_loan_payload()

            initial_loan["disbursement_date"] = (
                disbursement_date.isoformat()
            )

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=initial_loan,
                ),
                owner.id,
            )

            account_id = account.id

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None
            assert cycle.principal_amount == Decimal("100000.00")
            assert cycle.duration_days == 100
            assert cycle.daily_collection_amount == Decimal("1000.00")

            print("[PASS] Active LoanCycle created.")
            print("[PASS] Principal and daily collection verified.")

            # ---------------------------------
            # 5. Record two valid payments
            # ---------------------------------

            first_payment = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("50000.00"),
                payment_method="CASH",
                collection_date=first_payment_date,
                created_by=owner.id,
            )

            second_payment = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("50000.00"),
                payment_method="UPI",
                collection_date=completion_date,
                created_by=owner.id,
            )

            db.add_all([
                first_payment,
                second_payment,
            ])

            db.flush()

            transaction_ids.extend([
                first_payment.id,
                second_payment.id,
            ])

            print("[PASS] First payment of Rs. 50,000 recorded.")
            print("[PASS] Second payment of Rs. 50,000 recorded.")
            print("[PASS] Total repayment equals principal.")

            # ---------------------------------
            # 6. Retrieve Account Details
            # ---------------------------------

            details = get_account_details(
                db,
                account.id,
            )

            assert details is not None
            assert details.financial_summary is not None

            summary = details.financial_summary

            # ---------------------------------
            # 7. Verify financial totals
            # ---------------------------------

            assert summary.total_collected == Decimal("100000.00")
            assert summary.outstanding_principal == Decimal("0.00")

            print("[PASS] Total collected = Rs. 1,00,000.")
            print("[PASS] Outstanding principal = Rs. 0.")

            # ---------------------------------
            # 8. Verify actual completion date
            # ---------------------------------

            assert summary.actual_completion_date == completion_date

            assert (
                summary.actual_repayment_duration_days == 8
            )

            print("[PASS] Actual completion date verified.")
            print("[PASS] Actual repayment duration = 8 days.")

            # ---------------------------------
            # 9. Verify account remains active
            # ---------------------------------

            assert details.account.status == "ACTIVE"
            assert details.current_loan_cycle.status == "ACTIVE"

            print("[PASS] Fully repaid account remains ACTIVE.")
            print("[PASS] LoanCycle remains ACTIVE.")

            print("\nALL ACTUAL REPAYMENT COMPLETION TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print(
                "\n[INFO] Repayment Completion test transaction rolled back."
            )

    # ---------------------------------
    # 10. Verify database cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        if account_id is not None:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

            remaining_cycles = verification_db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_id
                )
            ).all()

            assert len(remaining_cycles) == 0

        if customer_id is not None:

            assert verification_db.get(
                Customer,
                customer_id,
            ) is None

        if batch_id is not None:

            assert verification_db.get(
                CollectionBatch,
                batch_id,
            ) is None

            remaining_transactions = verification_db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.batch_id == batch_id
                )
            ).all()

            assert len(remaining_transactions) == 0

        for transaction_id in transaction_ids:

            assert verification_db.get(
                CollectionTransaction,
                transaction_id,
            ) is None

        print("[PASS] Repayment Completion test database cleanup verified.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" REPAYMENT COMPLETION TEST COMPLETED")
    print("====================================")

# =========================================
# PHASE D: HISTORICAL LEAVE-DAY TEST
# =========================================

def test_historical_leave_days_after_override():

    from datetime import timedelta
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import CollectionCorrectionCreate

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account, get_account_details
    from app.services.leave_service import mark_account_leave
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )
    from app.services.collection_financial_service import (
        get_historical_leave_days,
    )

    print("\n====================================")
    print(" HISTORICAL LEAVE-DAY TEST")
    print("====================================\n")

    customer_id = None
    account_id = None
    cycle_id = None
    batch_id = None

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create customer
            # ---------------------------------

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Historical Leave Test Customer",
                    mobile_number=(
                        "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create Account and LoanCycle
            # ---------------------------------

            today = date.today()

            disbursement_date = today - timedelta(days=10)

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000.00"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=disbursement_date,
                    ),
                ),
                owner.id,
            )

            account_id = account.id

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None

            cycle_id = cycle.id

            assert cycle.daily_collection_amount == Decimal("1000.00")

            print("[PASS] Account and LoanCycle created.")

            # ---------------------------------
            # 4. Define two historical leave dates
            # ---------------------------------

            first_leave_date = today - timedelta(days=3)
            second_leave_date = today - timedelta(days=2)
            original_payment_date = today - timedelta(days=4)

            # ---------------------------------
            # 5. Mark first leave date
            # ---------------------------------

            first_leave_result = mark_account_leave(
                db,
                account_id=account.id,
                collection_date=first_leave_date,
                marked_by=owner.id,
                reason="First historical leave",
            )

            assert first_leave_result["created_count"] == 1
            assert first_leave_result["skipped_count"] == 0

            print("[PASS] First historical leave marked.")

            # ---------------------------------
            # 6. Mark second leave date
            # ---------------------------------

            second_leave_result = mark_account_leave(
                db,
                account_id=account.id,
                collection_date=second_leave_date,
                marked_by=owner.id,
                reason="Second historical leave",
            )

            assert second_leave_result["created_count"] == 1
            assert second_leave_result["skipped_count"] == 0

            print("[PASS] Second historical leave marked.")

            # ---------------------------------
            # 7. Verify historical leave count
            # ---------------------------------

            leave_count_before = get_historical_leave_days(
                db,
                cycle.id,
            )

            assert leave_count_before == 2

            print("[PASS] Two distinct historical leave dates counted.")

            # ---------------------------------
            # 8. Create collection batch
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            batch_id = batch.id

            # ---------------------------------
            # 9. Create original payment
            # ---------------------------------

            original_transaction = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("1000.00"),
                payment_method="CASH",
                collection_date=original_payment_date,
                created_by=owner.id,
            )

            db.add(original_transaction)
            db.flush()

            original_transaction_id = original_transaction.id

            original_status = DailyAccountStatus(
                loan_cycle_id=cycle.id,
                collection_date=original_payment_date,
                status="COLLECTED",
                created_by=owner.id,
            )

            db.add(original_status)
            db.flush()

            print("[PASS] Original payment and COLLECTED status created.")

            # ---------------------------------
            # 10. Correct payment onto first LEAVE date
            # ---------------------------------

            correction = correct_collection_transaction(
                db,
                transaction_id=original_transaction_id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("1000.00"),
                    payment_method="UPI",
                    collection_date=first_leave_date,
                    reason="Move payment onto historical leave date",
                    confirm_leave_override=True,
                ),
                corrected_by=owner.id,
            )

            assert correction is not None

            print("[PASS] Payment correction onto LEAVE date succeeded.")

            # ---------------------------------
            # 11. Verify current daily statuses
            # ---------------------------------

            first_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle.id,
                    DailyAccountStatus.collection_date == first_leave_date,
                )
            )

            second_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle.id,
                    DailyAccountStatus.collection_date == second_leave_date,
                )
            )

            assert first_status is not None
            assert first_status.status == "COLLECTED"

            assert second_status is not None
            assert second_status.status == "LEAVE"

            print("[PASS] First leave date now has COLLECTED status.")
            print("[PASS] Second leave date remains LEAVE.")

            # ---------------------------------
            # 12. Verify immutable leave history
            # ---------------------------------

            leave_audits = db.scalars(
                select(AuditLog).where(
                    AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                    AuditLog.action == "LEAVE_MARKED",
                    AuditLog.new_values["loan_cycle_id"].astext
                    == str(cycle.id),
                )
            ).all()

            assert len(leave_audits) == 2

            historical_dates = {
                audit.new_values["collection_date"]
                for audit in leave_audits
            }

            assert historical_dates == {
                str(first_leave_date),
                str(second_leave_date),
            }

            print("[PASS] Both original LEAVE_MARKED audit events preserved.")

            # ---------------------------------
            # 13. Verify correction audit
            # ---------------------------------

            override_audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.record_id == first_status.id,
                    AuditLog.action == "LEAVE_OVERRIDE_CORRECTION",
                )
            )

            assert override_audit is not None
            assert override_audit.old_values["status"] == "LEAVE"
            assert (
                override_audit.old_values["leave_reason"]
                == "First historical leave"
            )

            print("[PASS] Original leave details preserved in correction audit.")

            # ---------------------------------
            # 14. Verify historical vs effective leave count
            # ---------------------------------

            leave_count_after = get_historical_leave_days(
                db,
                cycle.id,
            )

            assert leave_count_after == 2

            print("[PASS] Historical AuditLog leave count remains 2 after override.")

            # ---------------------------------
            # 15. Verify Account Details effective leave count
            # ---------------------------------

            details = get_account_details(
                db,
                account.id,
            )

            assert details is not None
            assert details.financial_summary is not None

            assert details.financial_summary.total_leave_days == 1

            print("[PASS] Account Details reports 1 effective leave day after override.")

            print("\nALL HISTORICAL LEAVE-DAY TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Historical Leave test transaction rolled back.")

    # ---------------------------------
    # 16. Verify rollback cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        if account_id is not None:

            assert verification_db.get(
                Account,
                account_id,
            ) is None

            remaining_cycles = verification_db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_id
                )
            ).all()

            assert len(remaining_cycles) == 0

        if customer_id is not None:

            assert verification_db.get(
                Customer,
                customer_id,
            ) is None

        if batch_id is not None:

            assert verification_db.get(
                CollectionBatch,
                batch_id,
            ) is None

            remaining_transactions = verification_db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.batch_id == batch_id
                )
            ).all()

            assert len(remaining_transactions) == 0

        if cycle_id is not None:

            remaining_statuses = verification_db.scalars(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id
                )
            ).all()

            assert len(remaining_statuses) == 0

        print("[PASS] Historical Leave test database cleanup verified.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" HISTORICAL LEAVE TEST COMPLETED")
    print("====================================")

# =========================================
# PHASE D: CORRECTION-AWARE COMPLETION TEST
# =========================================

def test_correction_aware_completion():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.collection import CollectionCorrectionCreate

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account, get_account_details
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )

    customer_id = None
    account_id = None
    batch_id = None
    transaction_ids = []

    print("\n====================================")
    print(" CORRECTION-AWARE COMPLETION TEST")
    print("====================================\n")

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            # ---------------------------------
            # 1. Find active owner
            # ---------------------------------

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )

            assert owner is not None

            print("[PASS] Active owner found.")

            # ---------------------------------
            # 2. Create customer
            # ---------------------------------

            mobile = (
                "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            )

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Correction Completion Test",
                    mobile_number=mobile,
                    area="Chennai",
                    notes="Temporary Phase D test",
                ),
                owner.id,
            )

            customer_id = customer.id

            print("[PASS] Test customer created.")

            # ---------------------------------
            # 3. Create account and LoanCycle
            # ---------------------------------

            today = date.today()

            disbursement_date = today - timedelta(days=10)
            first_payment_date = today - timedelta(days=4)
            original_completion_date = today - timedelta(days=3)
            corrected_completion_date = today - timedelta(days=2)
            incomplete_date = today - timedelta(days=1)

            initial_loan = make_initial_loan_payload()

            initial_loan["disbursement_date"] = (
                disbursement_date.isoformat()
            )

            account = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=initial_loan,
                ),
                owner.id,
            )

            account_id = account.id

            cycle = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == account.id,
                    LoanCycle.status == "ACTIVE",
                )
            )

            assert cycle is not None
            assert cycle.principal_amount == Decimal("100000.00")
            assert cycle.daily_collection_amount == Decimal("1000.00")

            print("[PASS] Account and LoanCycle created.")

            # ---------------------------------
            # 4. Create collection batch
            # ---------------------------------

            batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )

            db.add(batch)
            db.flush()

            batch_id = batch.id

            print("[PASS] Collection batch created.")

            # ---------------------------------
            # 5. Create two payments
            # ---------------------------------

            first_payment = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("50000.00"),
                payment_method="CASH",
                collection_date=first_payment_date,
                created_by=owner.id,
            )

            second_payment = CollectionTransaction(
                batch_id=batch.id,
                loan_cycle_id=cycle.id,
                amount=Decimal("50000.00"),
                payment_method="UPI",
                collection_date=original_completion_date,
                created_by=owner.id,
            )

            db.add_all([
                first_payment,
                second_payment,
            ])

            db.flush()

            transaction_ids.extend([
                first_payment.id,
                second_payment.id,
            ])

            print("[PASS] Two original payments recorded.")

            # ---------------------------------
            # 6. Verify original completion
            # ---------------------------------

            details = get_account_details(db, account.id)

            assert details is not None

            summary = details.financial_summary

            assert summary.total_collected == Decimal("100000.00")
            assert summary.outstanding_principal == Decimal("0.00")

            assert (
                summary.actual_completion_date
                == original_completion_date
            )

            print("[PASS] Original completion date verified.")

            # ---------------------------------
            # 7. First correction:
            #    Move final payment to a later date
            # ---------------------------------

            correction_1 = correct_collection_transaction(
                db,
                transaction_id=second_payment.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("50000.00"),
                    payment_method="UPI",
                    collection_date=corrected_completion_date,
                    reason="Move final payment to corrected date",
                ),
                corrected_by=owner.id,
            )

            assert correction_1 is not None

            replacement_1_id = (
                correction_1.replacement_transaction_id
            )

            replacement_1 = db.get(
                CollectionTransaction,
                replacement_1_id,
            )

            assert replacement_1 is not None
            assert replacement_1.amount == Decimal("50000.00")
            assert replacement_1.collection_date == corrected_completion_date

            transaction_ids.append(replacement_1_id)

            print("[PASS] First payment correction created.")

            # ---------------------------------
            # 8. Verify completion date moved
            # ---------------------------------

            details = get_account_details(db, account.id)

            summary = details.financial_summary

            assert summary.total_collected == Decimal("100000.00")
            assert summary.outstanding_principal == Decimal("0.00")

            assert (
                summary.actual_completion_date
                == corrected_completion_date
            )

            assert summary.actual_repayment_duration_days == 8

            print("[PASS] Completion date moved after correction.")
            print("[PASS] Fully repaid balance remains zero.")

            # ---------------------------------
            # 9. Second correction:
            #    Reduce final payment from 50k to 40k
            #    and move it to another date.
            # ---------------------------------

            correction_2 = correct_collection_transaction(
                db,
                transaction_id=replacement_1_id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("40000.00"),
                    payment_method="CASH",
                    collection_date=incomplete_date,
                    reason="Correct final payment amount",
                ),
                corrected_by=owner.id,
            )

            assert correction_2 is not None

            replacement_2_id = (
                correction_2.replacement_transaction_id
            )

            replacement_2 = db.get(
                CollectionTransaction,
                replacement_2_id,
            )

            assert replacement_2 is not None
            assert replacement_2.amount == Decimal("40000.00")
            assert replacement_2.collection_date == incomplete_date

            transaction_ids.append(replacement_2_id)

            print("[PASS] Second correction in chain created.")

            # ---------------------------------
            # 10. Verify incomplete repayment
            # ---------------------------------

            details = get_account_details(db, account.id)

            summary = details.financial_summary

            assert summary.total_collected == Decimal("90000.00")
            assert summary.outstanding_principal == Decimal("10000.00")

            assert summary.actual_completion_date is None
            assert summary.actual_repayment_duration_days is None

            print("[PASS] Effective collection recalculated to Rs. 90,000.")
            print("[PASS] Outstanding recalculated to Rs. 10,000.")
            print("[PASS] Completion date reset to None.")
            print("[PASS] Repayment duration reset to None.")

            # ---------------------------------
            # 11. Verify correction chain
            # ---------------------------------

            correction_records = db.scalars(
                select(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.original_transaction_id.in_(
                        [
                            second_payment.id,
                            replacement_1_id,
                        ]
                    )
                )
            ).all()

            assert len(correction_records) == 2

            original_payment = db.get(
                CollectionTransaction,
                second_payment.id,
            )

            assert original_payment.amount == Decimal("50000.00")
            assert original_payment.collection_date == original_completion_date

            assert replacement_1.amount == Decimal("50000.00")
            assert replacement_1.collection_date == corrected_completion_date

            assert replacement_2.amount == Decimal("40000.00")
            assert replacement_2.collection_date == incomplete_date

            print("[PASS] Both correction records preserved.")
            print("[PASS] Original payment remains unchanged.")
            print("[PASS] Intermediate replacement remains unchanged.")
            print("[PASS] Latest replacement verified.")

            print("\nALL CORRECTION-AWARE COMPLETION TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print(
                "\n[INFO] Correction Completion test transaction rolled back."
            )

    # ---------------------------------
    # 12. Verify cleanup
    # ---------------------------------

    verification_db = SessionLocal()

    try:

        if account_id is not None:

            assert verification_db.get(Account, account_id) is None

            remaining_cycles = verification_db.scalars(
                select(LoanCycle).where(
                    LoanCycle.account_id == account_id
                )
            ).all()

            assert len(remaining_cycles) == 0

        if customer_id is not None:

            assert verification_db.get(Customer, customer_id) is None

        if batch_id is not None:

            assert verification_db.get(CollectionBatch, batch_id) is None

            remaining_transactions = verification_db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.batch_id == batch_id
                )
            ).all()

            assert len(remaining_transactions) == 0

            remaining_corrections = verification_db.scalars(
                select(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.original_transaction_id.in_(
                        transaction_ids
                    )
                )
            ).all()

            assert len(remaining_corrections) == 0

        print("[PASS] Correction Completion test database cleanup verified.")

    finally:

        verification_db.close()

    print("\n====================================")
    print(" CORRECTION COMPLETION TEST COMPLETED")
    print("====================================")


# =========================================
# COMBINED CUSTOMER SUBMISSION TESTS
# =========================================

def test_customer_collection_submission_service():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select, func
    from sqlalchemy.orm import Session

    from app.db.database import engine, SessionLocal
    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import (
        CollectionPaymentCreate,
        CustomerCollectionSubmissionCreate,
        CustomerSubmissionLeaveAction,
    )

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_service import create_customer_submission

    print("\n====================================")
    print(" COMBINED SUBMISSION SERVICE TESTS")
    print("====================================\n")

    customer_id = None
    account_ids = []

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )
            assert owner is not None

            mobile = "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Combined Submission Service Test",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )
            customer_id = customer.id

            loan_data = LoanCycleCreate(
                principal_amount=Decimal("100000.00"),
                duration_days=100,
                interest_rate=0,
                disbursement_date=date.today() - timedelta(days=5),
            )

            accounts = []
            cycles = []
            for _ in range(4):
                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer.id,
                        assignment_method="AUTO",
                        initial_loan=loan_data,
                    ),
                    owner.id,
                )
                accounts.append(account)
                account_ids.append(account.id)
                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )
                assert cycle is not None
                cycles.append(cycle)

            acc1, acc2, acc3, acc4 = accounts
            cyc1, cyc2, cyc3, cyc4 = cycles
            all_cycle_ids = [cyc1.id, cyc2.id, cyc3.id, cyc4.id]

            # Helper to snapshot table counts for rollback verification.
            def snapshot_counts():
                batch_cnt = db.scalar(
                    select(func.count(CollectionBatch.id)).where(
                        CollectionBatch.customer_id == customer.id
                    )
                )
                tx_cnt = db.scalar(
                    select(func.count(CollectionTransaction.id)).where(
                        CollectionTransaction.loan_cycle_id.in_(all_cycle_ids)
                    )
                )
                status_cnt = db.scalar(
                    select(func.count(DailyAccountStatus.id)).where(
                        DailyAccountStatus.loan_cycle_id.in_(all_cycle_ids)
                    )
                )
                audit_cnt = db.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.record_type.in_([
                            "COLLECTION_BATCH",
                            "COLLECTION_TRANSACTION",
                            "DAILY_ACCOUNT_STATUS",
                        ])
                    )
                )
                idem_cnt = db.scalar(
                    select(func.count(CustomerSubmissionIdempotency.id)).where(
                        CustomerSubmissionIdempotency.customer_id == customer.id
                    )
                )
                return batch_cnt, tx_cnt, status_cnt, audit_cnt, idem_cnt

            # ---------------------------------
            # TEST 1: Payment-only combined submission
            # ---------------------------------
            day_1 = date.today() - timedelta(days=3)
            key_1 = uuid4()

            res_1 = create_customer_submission(
                db,
                CustomerCollectionSubmissionCreate(
                    customer_id=customer.id,
                    idempotency_key=key_1,
                    collection_date=day_1,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc1.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                    ],
                ),
                owner.id,
            )

            assert res_1["success"] is True
            assert res_1["submission_type"] == "PAYMENT_ONLY"
            assert res_1["batch_id"] is not None
            assert res_1["total_payment_amount"] == Decimal("1000.00")
            assert res_1["transaction_count"] == 1
            assert res_1["leave_actions"]["created_count"] == 0
            assert res_1["leave_actions"]["skipped_count"] == 0
            print("[PASS] Payment-only combined submission creates 1 CollectionBatch.")

            # ---------------------------------
            # TEST 2: Leave-only combined submission (0 batches, 0 transactions)
            # ---------------------------------
            key_2 = uuid4()
            before_leave_only_batches = db.scalar(
                select(func.count(CollectionBatch.id)).where(
                    CollectionBatch.customer_id == customer.id
                )
            )
            before_leave_only_txs = db.scalar(
                select(func.count(CollectionTransaction.id)).where(
                    CollectionTransaction.loan_cycle_id.in_(all_cycle_ids)
                )
            )

            res_2 = create_customer_submission(
                db,
                CustomerCollectionSubmissionCreate(
                    customer_id=customer.id,
                    idempotency_key=key_2,
                    collection_date=day_1,
                    leave_actions=[
                        CustomerSubmissionLeaveAction(
                            account_id=acc2.id,
                            reason="  Out of town  ",
                        ),
                    ],
                ),
                owner.id,
            )

            assert res_2["success"] is True
            assert res_2["submission_type"] == "LEAVE_ONLY"
            assert res_2["batch_id"] is None
            assert res_2["total_payment_amount"] == Decimal("0.00")
            assert res_2["transaction_count"] == 0
            assert res_2["leave_actions"]["created_count"] == 1
            assert res_2["leave_actions"]["statuses"][0]["leave_reason"] == "Out of town"
            assert db.scalar(
                select(func.count(CollectionBatch.id)).where(
                    CollectionBatch.customer_id == customer.id
                )
            ) == before_leave_only_batches
            assert db.scalar(
                select(func.count(CollectionTransaction.id)).where(
                    CollectionTransaction.loan_cycle_id.in_(all_cycle_ids)
                )
            ) == before_leave_only_txs
            assert db.scalar(
                select(CollectionBatch).where(
                    CollectionBatch.idempotency_key == key_2
                )
            ) is None
            idem_2 = db.scalar(
                select(CustomerSubmissionIdempotency).where(
                    CustomerSubmissionIdempotency.idempotency_key == key_2
                )
            )
            assert idem_2 is not None
            assert idem_2.submission_type == "LEAVE_ONLY"
            assert idem_2.batch_id is None
            print("[PASS] Leave-only submission created 0 CollectionBatch and 0 CollectionTransaction rows.")

            # Replay leave-only submission
            before_leave_replay = snapshot_counts()
            res_2_replay = create_customer_submission(
                db,
                CustomerCollectionSubmissionCreate(
                    customer_id=customer.id,
                    idempotency_key=key_2,
                    collection_date=day_1,
                    leave_actions=[
                        CustomerSubmissionLeaveAction(
                            account_id=acc2.id,
                            reason="Out of town",
                        ),
                    ],
                ),
                owner.id,
            )
            assert res_2_replay == res_2
            assert snapshot_counts() == before_leave_replay
            print("[PASS] Leave-only idempotent replay returned exact original result.")

            # ---------------------------------
            # TEST 3: Multiple payments + leave actions
            # ---------------------------------
            day_2 = date.today() - timedelta(days=2)
            key_3 = uuid4()

            res_3 = create_customer_submission(
                db,
                CustomerCollectionSubmissionCreate(
                    customer_id=customer.id,
                    idempotency_key=key_3,
                    collection_date=day_2,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc1.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc1.id,
                            amount=Decimal("2000.00"),
                            payment_method="UPI",
                        ),
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                    ],
                    leave_actions=[
                        CustomerSubmissionLeaveAction(
                            account_id=acc3.id,
                            reason="Medical leave",
                        ),
                        CustomerSubmissionLeaveAction(
                            account_id=acc4.id,
                            reason=None,
                        ),
                    ],
                ),
                owner.id,
            )

            assert res_3["success"] is True
            assert res_3["submission_type"] == "COMBINED"
            assert res_3["batch_id"] is not None
            assert res_3["total_payment_amount"] == Decimal("4000.00")
            assert res_3["transaction_count"] == 3
            assert res_3["leave_actions"]["created_count"] == 2
            assert res_3["leave_actions"]["skipped_count"] == 0
            print("[PASS] Multiple payments and leave actions in one submission.")

            # ---------------------------------
            # TEST 4: Invalid payment causes complete rollback (incl. leaves)
            # ---------------------------------
            day_3 = date.today() - timedelta(days=1)
            before_counts = snapshot_counts()
            bad_payment_key = uuid4()

            try:
                create_customer_submission(
                    db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=customer.id,
                        idempotency_key=bad_payment_key,
                        collection_date=day_3,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc1.id,
                                amount=Decimal("1000.00"),
                                payment_method="CASH",
                            ),
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc2.id,
                                amount=Decimal("500.00"),  # below daily collection
                                payment_method="CASH",
                            ),
                        ],
                        leave_actions=[
                            CustomerSubmissionLeaveAction(
                                account_id=acc3.id,
                                reason="Should roll back",
                            ),
                        ],
                    ),
                    owner.id,
                )
                raise AssertionError("Invalid payment should have failed.")
            except ValueError as exc:
                assert "daily collection" in str(exc).lower()

            assert snapshot_counts() == before_counts
            assert db.scalar(
                select(CollectionBatch).where(
                    CollectionBatch.idempotency_key == bad_payment_key
                )
            ) is None
            assert db.scalar(
                select(CustomerSubmissionIdempotency).where(
                    CustomerSubmissionIdempotency.idempotency_key == bad_payment_key
                )
            ) is None
            print("[PASS] Invalid payment rolled back batch, payments, leaves, audits, and idempotency.")

            # ---------------------------------
            # TEST 5: Invalid leave causes complete rollback (incl. payments)
            # ---------------------------------
            before_counts = snapshot_counts()
            bad_leave_key = uuid4()

            try:
                create_customer_submission(
                    db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=customer.id,
                        idempotency_key=bad_leave_key,
                        collection_date=day_3,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc1.id,
                                amount=Decimal("2000.00"),
                                payment_method="UPI",
                            ),
                        ],
                        leave_actions=[
                            CustomerSubmissionLeaveAction(
                                account_id=acc3.id,
                                reason="Valid leave that must roll back",
                            ),
                            CustomerSubmissionLeaveAction(
                                account_id=uuid4(),  # unknown account
                                reason="Invalid account",
                            ),
                        ],
                    ),
                    owner.id,
                )
                raise AssertionError("Invalid leave action should have failed.")
            except ValueError as exc:
                assert "Account not found" in str(exc)

            assert snapshot_counts() == before_counts
            assert db.scalar(
                select(CollectionBatch).where(
                    CollectionBatch.idempotency_key == bad_leave_key
                )
            ) is None
            assert db.scalar(
                select(CustomerSubmissionIdempotency).where(
                    CustomerSubmissionIdempotency.idempotency_key == bad_leave_key
                )
            ) is None
            print("[PASS] Invalid leave action rolled back batch, payments, leaves, audits, and idempotency.")

            # ---------------------------------
            # TEST 6: Existing COLLECTED cannot be overwritten by LEAVE
            # ---------------------------------
            res_collected_guard = create_customer_submission(
                db,
                CustomerCollectionSubmissionCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=day_1,
                    leave_actions=[
                        CustomerSubmissionLeaveAction(
                            account_id=acc1.id,  # already COLLECTED on day_1
                            reason="Attempt overwrite",
                        ),
                    ],
                ),
                owner.id,
            )

            assert res_collected_guard["leave_actions"]["created_count"] == 0
            assert res_collected_guard["leave_actions"]["skipped_count"] == 1
            day1_status_acc1 = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cyc1.id,
                    DailyAccountStatus.collection_date == day_1,
                )
            )
            assert day1_status_acc1.status == "COLLECTED"
            print("[PASS] Existing COLLECTED status preserved against LEAVE.")

            # ---------------------------------
            # TEST 7: Existing LEAVE requires explicit confirmation before payment
            # ---------------------------------
            before_counts = snapshot_counts()
            override_fail_key = uuid4()

            try:
                create_customer_submission(
                    db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=customer.id,
                        idempotency_key=override_fail_key,
                        collection_date=day_1,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc2.id,  # LEAVE on day_1
                                amount=Decimal("1000.00"),
                                payment_method="CASH",
                            ),
                        ],
                        leave_actions=[
                            CustomerSubmissionLeaveAction(
                                account_id=acc3.id,
                                reason="Must roll back on unconfirmed override",
                            ),
                        ],
                        confirm_leave_override=False,
                    ),
                    owner.id,
                )
                raise AssertionError("Unconfirmed LEAVE override should fail.")
            except ValueError as exc:
                assert "LEAVE" in str(exc)

            assert snapshot_counts() == before_counts

            res_override_ok = create_customer_submission(
                db,
                CustomerCollectionSubmissionCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=day_1,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                    ],
                    leave_actions=[
                        CustomerSubmissionLeaveAction(
                            account_id=acc3.id,
                            reason="Confirmed together",
                        ),
                    ],
                    confirm_leave_override=True,
                ),
                owner.id,
            )

            assert res_override_ok["transaction_count"] == 1
            assert res_override_ok["leave_actions"]["created_count"] == 1
            overridden_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cyc2.id,
                    DailyAccountStatus.collection_date == day_1,
                )
            )
            assert overridden_status.status == "COLLECTED"
            print("[PASS] Existing LEAVE requires confirmation and rolls back if unconfirmed.")

            # ---------------------------------
            # TEST 8: Idempotency replay (no duplicates)
            # ---------------------------------
            before_replay_counts = snapshot_counts()
            replay_res = create_customer_submission(
                db,
                CustomerCollectionSubmissionCreate(
                    customer_id=customer.id,
                    idempotency_key=key_3,
                    collection_date=day_2,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc1.id,
                            amount=Decimal("2000.00"),
                            payment_method="UPI",
                        ),
                        CollectionPaymentCreate(
                            loan_cycle_id=cyc1.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                    ],
                    leave_actions=[
                        CustomerSubmissionLeaveAction(
                            account_id=acc4.id,
                            reason="",
                        ),
                        CustomerSubmissionLeaveAction(
                            account_id=acc3.id,
                            reason="  Medical leave  ",
                        ),
                    ],
                ),
                owner.id,
            )

            assert replay_res["batch_id"] == res_3["batch_id"]
            assert replay_res["total_payment_amount"] == res_3["total_payment_amount"]
            assert replay_res["leave_actions"] == res_3["leave_actions"]
            assert snapshot_counts() == before_replay_counts
            print("[PASS] Idempotent replay returns original result without duplicates.")

            # ---------------------------------
            # TEST 9: Idempotency conflict on different payload
            # ---------------------------------
            try:
                create_customer_submission(
                    db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=customer.id,
                        idempotency_key=key_3,
                        collection_date=day_2,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc1.id,
                                amount=Decimal("1000.00"),
                                payment_method="CASH",
                            ),
                        ],
                    ),
                    owner.id,
                )
                raise AssertionError("Different payload should conflict.")
            except ValueError as exc:
                assert "Idempotency key already exists" in str(exc)

            print("[PASS] Idempotency conflict rejected on different payload.")

            # ---------------------------------
            # TEST 9B: Different confirm_leave_override conflicts
            # ---------------------------------
            try:
                create_customer_submission(
                    db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=customer.id,
                        idempotency_key=key_3,
                        collection_date=day_2,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc1.id,
                                amount=Decimal("1000.00"),
                                payment_method="CASH",
                            ),
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc1.id,
                                amount=Decimal("2000.00"),
                                payment_method="UPI",
                            ),
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc2.id,
                                amount=Decimal("1000.00"),
                                payment_method="CASH",
                            ),
                        ],
                        leave_actions=[
                            CustomerSubmissionLeaveAction(
                                account_id=acc3.id,
                                reason="Medical leave",
                            ),
                            CustomerSubmissionLeaveAction(
                                account_id=acc4.id,
                                reason=None,
                            ),
                        ],
                        confirm_leave_override=True,  # differs from False
                    ),
                    owner.id,
                )
                raise AssertionError(
                    "Different confirm_leave_override should conflict."
                )
            except ValueError as exc:
                assert "Idempotency key already exists" in str(exc)

            print("[PASS] Different confirm_leave_override treated as distinct payload (conflict).")

            # ---------------------------------
            # TEST 10: Same-account payment + leave conflict
            # ---------------------------------
            before_conflict_counts = snapshot_counts()
            try:
                create_customer_submission(
                    db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=customer.id,
                        idempotency_key=uuid4(),
                        collection_date=day_3,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc1.id,
                                amount=Decimal("1000.00"),
                                payment_method="CASH",
                            ),
                        ],
                        leave_actions=[
                            CustomerSubmissionLeaveAction(
                                account_id=acc1.id,
                                reason="Same account conflict",
                            ),
                        ],
                    ),
                    owner.id,
                )
                raise AssertionError("Same-account payment and leave should conflict.")
            except ValueError as exc:
                assert "same account" in str(exc).lower()

            assert snapshot_counts() == before_conflict_counts
            print("[PASS] Same-account payment + leave conflict rejected and rolled back.")

            # ---------------------------------
            # TEST 11: Audit records created for res_3
            # ---------------------------------
            batch3_audit = db.scalar(
                select(AuditLog).where(
                    AuditLog.record_type == "COLLECTION_BATCH",
                    AuditLog.record_id == res_3["batch_id"],
                )
            )
            assert batch3_audit is not None
            assert batch3_audit.action == "CREATED"
            assert batch3_audit.new_values["transaction_count"] == 3
            assert batch3_audit.new_values["leave_action_count"] == 2
            print("[PASS] AuditLog record verified for combined submission.")

            print("\nALL COMBINED SUBMISSION SERVICE TESTS PASSED.")

        finally:

            db.close()
            outer_transaction.rollback()

            print("\n[INFO] Combined submission service test transaction rolled back.")

    verification_db = SessionLocal()
    try:
        for account_id in account_ids:
            assert verification_db.get(Account, account_id) is None
        if customer_id is not None:
            assert verification_db.get(Customer, customer_id) is None
        print("[PASS] Combined submission service test cleanup verified.")
    finally:
        verification_db.close()


def test_customer_collection_submission_api():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from sqlalchemy import func, select, func
    from sqlalchemy.orm import Session

    from app.main import app
    from app.db.database import engine, get_db, SessionLocal
    from app.api.deps import get_current_owner
    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.services.customer_service import create_customer
    from app.services.account_service import create_account

    print("\n====================================")
    print(" COMBINED SUBMISSION API TESTS")
    print("====================================\n")

    customer_id = None
    account_ids = []

    with engine.connect() as connection:

        outer_transaction = connection.begin()

        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:

            owner = db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )
            assert owner is not None

            mobile = "9" + str(uuid4().int % 1_000_000_000).zfill(9)
            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Combined Submission API Test",
                    mobile_number=mobile,
                    area="Chennai",
                ),
                owner.id,
            )
            customer_id = customer.id

            accounts = []
            cycles = []
            for _ in range(3):
                account = create_account(
                    db,
                    AccountCreate(
                        customer_id=customer_id,
                        assignment_method="AUTO",
                        initial_loan={
                            **make_initial_loan_payload(),
                            "disbursement_date": (
                                date.today() - timedelta(days=5)
                            ).isoformat(),
                        },
                    ),
                    owner.id,
                )
                accounts.append(account)
                account_ids.append(account.id)
                cycle = db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == account.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )
                assert cycle is not None
                cycles.append(cycle)

            acc1, acc2, acc3 = accounts
            cyc1, cyc2, cyc3 = cycles
            all_cycle_ids = [cyc1.id, cyc2.id, cyc3.id]

            def snapshot_counts():
                return (
                    db.scalar(
                        select(func.count(CollectionBatch.id)).where(
                            CollectionBatch.customer_id == customer_id
                        )
                    ),
                    db.scalar(
                        select(func.count(CollectionTransaction.id)).where(
                            CollectionTransaction.loan_cycle_id.in_(all_cycle_ids)
                        )
                    ),
                    db.scalar(
                        select(func.count(DailyAccountStatus.id)).where(
                            DailyAccountStatus.loan_cycle_id.in_(all_cycle_ids)
                        )
                    ),
                    db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_type.in_([
                                "COLLECTION_BATCH",
                                "COLLECTION_TRANSACTION",
                                "DAILY_ACCOUNT_STATUS",
                            ])
                        )
                    ),
                    db.scalar(
                        select(func.count(CustomerSubmissionIdempotency.id)).where(
                            CustomerSubmissionIdempotency.customer_id == customer_id
                        )
                    ),
                )

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:

                day_1 = (date.today() - timedelta(days=2)).isoformat()
                day_2 = (date.today() - timedelta(days=1)).isoformat()

                # ---------------------------------
                # 1. Unauthenticated rejected (401)
                # ---------------------------------
                resp = client.post(
                    "/api/collections/customer-submission",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": str(uuid4()),
                        "collection_date": day_1,
                        "payments": [
                            {
                                "loan_cycle_id": str(cyc1.id),
                                "amount": "1000.00",
                                "payment_method": "CASH",
                            }
                        ],
                    },
                )
                assert resp.status_code == 401
                print("[PASS] Unauthenticated combined submission rejected (401).")

                app.dependency_overrides[get_current_owner] = lambda: owner

                # ---------------------------------
                # 2. Empty actions rejected (422)
                # ---------------------------------
                resp = client.post(
                    "/api/collections/customer-submission",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": str(uuid4()),
                        "collection_date": day_1,
                        "payments": [],
                        "leave_actions": [],
                    },
                )
                assert resp.status_code == 422
                print("[PASS] Empty submission rejected (422).")

                # ---------------------------------
                # 3. Combined submission success (201)
                # ---------------------------------
                combined_key = str(uuid4())
                combined_payload = {
                    "customer_id": str(customer_id),
                    "idempotency_key": combined_key,
                    "collection_date": day_1,
                    "payments": [
                        {
                            "loan_cycle_id": str(cyc1.id),
                            "amount": "1000.00",
                            "payment_method": "CASH",
                        },
                        {
                            "loan_cycle_id": str(cyc2.id),
                            "amount": "2000.00",
                            "payment_method": "UPI",
                        },
                    ],
                    "leave_actions": [
                        {
                            "account_id": str(acc3.id),
                            "reason": "Shop closed",
                        }
                    ],
                    "confirm_leave_override": False,
                }

                resp = client.post(
                    "/api/collections/customer-submission",
                    json=combined_payload,
                )
                assert resp.status_code == 201, resp.text
                body = resp.json()
                assert body["success"] is True
                assert Decimal(body["total_payment_amount"]) == Decimal("3000.00")
                assert body["transaction_count"] == 2
                assert body["leave_actions"]["created_count"] == 1
                print("[PASS] Combined submission API succeeded (201).")

                # ---------------------------------
                # 4. Idempotent replay (201) & conflict (409)
                # ---------------------------------
                before_replay = snapshot_counts()
                replay_resp = client.post(
                    "/api/collections/customer-submission",
                    json=combined_payload,
                )
                assert replay_resp.status_code == 201, replay_resp.text
                assert replay_resp.json()["batch_id"] == body["batch_id"]
                assert snapshot_counts() == before_replay

                conflict_resp = client.post(
                    "/api/collections/customer-submission",
                    json={
                        **combined_payload,
                        "leave_actions": [
                            {
                                "account_id": str(acc3.id),
                                "reason": "Changed reason",
                            }
                        ],
                    },
                )
                assert conflict_resp.status_code == 409, conflict_resp.text

                # Cross-endpoint conflict: reusing combined key on POST /collections
                cross_conflict_resp = client.post(
                    "/api/collections",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": combined_key,
                        "collection_date": day_1,
                        "payments": [
                            {
                                "loan_cycle_id": str(cyc1.id),
                                "amount": "1000.00",
                                "payment_method": "CASH",
                            },
                            {
                                "loan_cycle_id": str(cyc2.id),
                                "amount": "2000.00",
                                "payment_method": "UPI",
                            },
                        ],
                    },
                )
                assert cross_conflict_resp.status_code == 409, cross_conflict_resp.text
                print("[PASS] Combined submission API idempotency replay, conflict & cross-endpoint conflict verified.")

                # ---------------------------------
                # 4B. Leave-only API (0 CollectionBatch)
                # ---------------------------------
                leave_only_key = str(uuid4())
                batches_before_leave = db.scalar(
                    select(func.count(CollectionBatch.id)).where(
                        CollectionBatch.customer_id == customer_id
                    )
                )
                leave_only_resp = client.post(
                    "/api/collections/customer-submission",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": leave_only_key,
                        "collection_date": day_2,
                        "payments": [],
                        "leave_actions": [
                            {
                                "account_id": str(acc3.id),
                                "reason": "Leave-only API test",
                            }
                        ],
                    },
                )
                assert leave_only_resp.status_code == 201, leave_only_resp.text
                leave_body = leave_only_resp.json()
                assert leave_body["submission_type"] == "LEAVE_ONLY"
                assert leave_body["batch_id"] is None
                assert leave_body["transaction_count"] == 0
                assert Decimal(leave_body["total_payment_amount"]) == Decimal("0.00")
                assert leave_body["leave_actions"]["created_count"] == 1
                assert db.scalar(
                    select(func.count(CollectionBatch.id)).where(
                        CollectionBatch.customer_id == customer_id
                    )
                ) == batches_before_leave

                # Reusing leave-only key on POST /collections must return 409
                leave_cross_conflict = client.post(
                    "/api/collections",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": leave_only_key,
                        "collection_date": day_2,
                        "payments": [
                            {
                                "loan_cycle_id": str(cyc1.id),
                                "amount": "1000.00",
                                "payment_method": "CASH",
                            }
                        ],
                    },
                )
                assert leave_cross_conflict.status_code == 409, leave_cross_conflict.text
                print("[PASS] Leave-only API creates 0 CollectionBatch and blocks cross-endpoint key reuse.")

                # ---------------------------------
                # 5. Atomic rollback via API on invalid leave
                # ---------------------------------
                acc3.status = "CLOSED"
                db.commit()
                before_rollback = snapshot_counts()

                fail_resp = client.post(
                    "/api/collections/customer-submission",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": str(uuid4()),
                        "collection_date": day_2,
                        "payments": [
                            {
                                "loan_cycle_id": str(cyc1.id),
                                "amount": "1000.00",
                                "payment_method": "CASH",
                            }
                        ],
                        "leave_actions": [
                            {
                                "account_id": str(acc3.id),
                                "reason": "Closed account leave",
                            }
                        ],
                    },
                )
                assert fail_resp.status_code == 409, fail_resp.text
                assert snapshot_counts() == before_rollback
                print("[PASS] Failed combined API submission rolled back all records.")

                # ---------------------------------
                # 6. Backward compatibility of existing endpoints
                # ---------------------------------
                pay_only_key = str(uuid4())
                pay_only_resp = client.post(
                    "/api/collections",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": pay_only_key,
                        "collection_date": day_2,
                        "payments": [
                            {
                                "loan_cycle_id": str(cyc1.id),
                                "amount": "1000.00",
                                "payment_method": "CASH",
                            }
                        ],
                    },
                )
                assert pay_only_resp.status_code == 201, pay_only_resp.text

                # Cross-endpoint replay of identical PAYMENT_ONLY payload works
                replay_on_combined = client.post(
                    "/api/collections/customer-submission",
                    json={
                        "customer_id": str(customer_id),
                        "idempotency_key": pay_only_key,
                        "collection_date": day_2,
                        "payments": [
                            {
                                "loan_cycle_id": str(cyc1.id),
                                "amount": "1000.00",
                                "payment_method": "CASH",
                            }
                        ],
                    },
                )
                assert replay_on_combined.status_code == 201, replay_on_combined.text
                assert replay_on_combined.json()["batch_id"] == pay_only_resp.json()["id"]

                acc_leave_resp = client.post(
                    "/api/collections/leave/account",
                    json={
                        "account_id": str(acc2.id),
                        "collection_date": day_2,
                        "reason": "Account leave",
                    },
                )
                assert acc_leave_resp.status_code == 200, acc_leave_resp.text
                assert acc_leave_resp.json()["created_count"] == 1

                cust_leave_resp = client.post(
                    "/api/collections/leave/customer",
                    json={
                        "customer_id": str(customer_id),
                        "collection_date": date.today().isoformat(),
                        "reason": "Customer leave",
                    },
                )
                assert cust_leave_resp.status_code == 200, cust_leave_resp.text
                assert cust_leave_resp.json()["created_count"] == 2  # acc1, acc2 (acc3 CLOSED)
                print("[PASS] Existing payment, account-leave, and customer-leave endpoints operational.")

            print("\nALL COMBINED SUBMISSION API TESTS PASSED.")

        finally:

            app.dependency_overrides.clear()
            db.close()
            outer_transaction.rollback()
            print("\n[INFO] Combined submission API test transaction rolled back.")

    verification_db = SessionLocal()
    try:
        for account_id in account_ids:
            assert verification_db.get(Account, account_id) is None
        if customer_id is not None:
            assert verification_db.get(Customer, customer_id) is None
        print("[PASS] Combined submission API test cleanup verified.")
    finally:
        verification_db.close()


def test_customer_submission_idempotency_concurrency():

    from datetime import date, timedelta
    from decimal import Decimal
    from threading import Barrier
    from concurrent.futures import ThreadPoolExecutor
    from uuid import uuid4

    from sqlalchemy import delete, func, or_, select

    from app.db.database import SessionLocal
    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.collection import (
        CollectionPaymentCreate,
        CustomerCollectionSubmissionCreate,
        CustomerSubmissionLeaveAction,
    )

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_service import create_customer_submission

    print("\n====================================")
    print(" COMBINED SUBMISSION CONCURRENCY TESTS")
    print("====================================\n")

    customer_ids = []
    account_ids = []
    cycle_ids = []

    try:

        # ---------------------------------
        # 1. Create committed test fixtures
        # ---------------------------------
        setup_db = SessionLocal()
        try:
            owner = setup_db.scalar(
                select(Owner)
                .where(Owner.is_active.is_(True))
                .limit(1)
            )
            assert owner is not None
            owner_id = owner.id

            def create_committed_customer(name_prefix):
                mobile = "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                cust = create_customer(
                    setup_db,
                    CustomerCreate(
                        full_name=f"{name_prefix} {mobile}",
                        mobile_number=mobile,
                        area="Chennai",
                    ),
                    owner_id,
                )
                customer_ids.append(cust.id)
                return cust

            def create_committed_account(cust_id):
                acc = create_account(
                    setup_db,
                    AccountCreate(
                        customer_id=cust_id,
                        assignment_method="AUTO",
                        initial_loan={
                            **make_initial_loan_payload(),
                            "disbursement_date": (
                                date.today() - timedelta(days=5)
                            ).isoformat(),
                        },
                    ),
                    owner_id,
                )
                account_ids.append(acc.id)
                cyc = setup_db.scalar(
                    select(LoanCycle).where(
                        LoanCycle.account_id == acc.id,
                        LoanCycle.status == "ACTIVE",
                    )
                )
                assert cyc is not None
                cycle_ids.append(cyc.id)
                return acc, cyc

            cust_a = create_committed_customer("Concurrency Cust A")
            cust_b = create_committed_customer("Concurrency Cust B")

            acc_a1, cyc_a1 = create_committed_account(cust_a.id)
            acc_a2, cyc_a2 = create_committed_account(cust_a.id)
            acc_a3, cyc_a3 = create_committed_account(cust_a.id)
            acc_b1, cyc_b1 = create_committed_account(cust_b.id)

            print("[PASS] Committed concurrency test customers and accounts created.")
        finally:
            setup_db.close()

        # ---------------------------------
        # SCENARIO A: Identical concurrent submissions
        # ---------------------------------
        day_a = date.today() - timedelta(days=3)
        key_a = uuid4()
        barrier_a = Barrier(2)

        def run_scenario_a():
            worker_db = SessionLocal()
            try:
                barrier_a.wait(timeout=15)
                return create_customer_submission(
                    worker_db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=cust_a.id,
                        idempotency_key=key_a,
                        collection_date=day_a,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc_a1.id,
                                amount=Decimal("1000.00"),
                                payment_method="CASH",
                            ),
                            CollectionPaymentCreate(
                                loan_cycle_id=cyc_a2.id,
                                amount=Decimal("2000.00"),
                                payment_method="UPI",
                            ),
                        ],
                        leave_actions=[
                            CustomerSubmissionLeaveAction(
                                account_id=acc_a3.id,
                                reason="Concurrent test leave",
                            ),
                        ],
                    ),
                    owner_id,
                )
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures_a = [executor.submit(run_scenario_a) for _ in range(2)]
            results_a = [f.result(timeout=30) for f in futures_a]

        assert results_a[0]["batch_id"] is not None
        assert results_a[0]["batch_id"] == results_a[1]["batch_id"]
        assert results_a[0]["total_payment_amount"] == Decimal("3000.00")
        assert results_a[1]["total_payment_amount"] == Decimal("3000.00")
        assert results_a[0]["leave_actions"] == results_a[1]["leave_actions"]

        check_db = SessionLocal()
        try:
            idem_rows_a = check_db.scalars(
                select(CustomerSubmissionIdempotency).where(
                    CustomerSubmissionIdempotency.idempotency_key == key_a
                )
            ).all()
            assert len(idem_rows_a) == 1

            batch_rows_a = check_db.scalars(
                select(CollectionBatch).where(
                    CollectionBatch.idempotency_key == key_a
                )
            ).all()
            assert len(batch_rows_a) == 1

            tx_rows_a = check_db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.batch_id == batch_rows_a[0].id
                )
            ).all()
            assert len(tx_rows_a) == 2

            status_rows_a = check_db.scalars(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id.in_([
                        cyc_a1.id,
                        cyc_a2.id,
                        cyc_a3.id,
                    ]),
                    DailyAccountStatus.collection_date == day_a,
                )
            ).all()
            assert len(status_rows_a) == 3

            batch_audits_a = check_db.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.record_type == "COLLECTION_BATCH",
                    AuditLog.record_id == batch_rows_a[0].id,
                )
            )
            tx_audits_a = check_db.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.record_type == "COLLECTION_TRANSACTION",
                    AuditLog.record_id.in_([tx.id for tx in tx_rows_a]),
                )
            )
            status_audits_a = check_db.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                    AuditLog.record_id.in_([st.id for st in status_rows_a]),
                )
            )
            assert batch_audits_a == 1
            assert tx_audits_a == 2
            assert status_audits_a == 3
            print("[PASS] Scenario A: Concurrent identical submissions persisted exactly once with no duplicate audits.")
        finally:
            check_db.close()

        # ---------------------------------
        # SCENARIO B: Concurrent different payloads, same key
        # ---------------------------------
        day_b = date.today() - timedelta(days=2)
        key_b = uuid4()
        barrier_b = Barrier(2)

        def run_scenario_b(amount_value):
            worker_db = SessionLocal()
            try:
                barrier_b.wait(timeout=15)
                try:
                    res = create_customer_submission(
                        worker_db,
                        CustomerCollectionSubmissionCreate(
                            customer_id=cust_a.id,
                            idempotency_key=key_b,
                            collection_date=day_b,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=cyc_a1.id,
                                    amount=amount_value,
                                    payment_method="CASH",
                                ),
                            ],
                            leave_actions=[
                                CustomerSubmissionLeaveAction(
                                    account_id=acc_a3.id,
                                    reason="Concurrent conflict leave",
                                ),
                            ],
                        ),
                        owner_id,
                    )
                    return ("OK", res)
                except ValueError as exc:
                    return ("CONFLICT", str(exc))
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures_b = [
                executor.submit(run_scenario_b, Decimal("1000.00")),
                executor.submit(run_scenario_b, Decimal("2000.00")),
            ]
            outcomes_b = [f.result(timeout=30) for f in futures_b]

        statuses_b = sorted(item[0] for item in outcomes_b)
        assert statuses_b == ["CONFLICT", "OK"], f"Unexpected outcomes: {outcomes_b}"
        conflict_msg_b = next(item[1] for item in outcomes_b if item[0] == "CONFLICT")
        assert "Idempotency key already exists" in conflict_msg_b

        check_db = SessionLocal()
        try:
            assert check_db.scalar(
                select(func.count(CustomerSubmissionIdempotency.id)).where(
                    CustomerSubmissionIdempotency.idempotency_key == key_b
                )
            ) == 1
            batch_b = check_db.scalar(
                select(CollectionBatch).where(
                    CollectionBatch.idempotency_key == key_b
                )
            )
            assert batch_b is not None
            assert check_db.scalar(
                select(func.count(CollectionTransaction.id)).where(
                    CollectionTransaction.batch_id == batch_b.id
                )
            ) == 1
            print("[PASS] Scenario B: Concurrent different payloads allowed 1 success and rejected 1 conflict.")
        finally:
            check_db.close()

        # ---------------------------------
        # SCENARIO C: Same key, different customers (cross-customer DB uniqueness)
        # ---------------------------------
        day_c = date.today() - timedelta(days=1)
        key_c = uuid4()
        barrier_c = Barrier(2)

        def run_scenario_c(target_customer_id, target_cycle_id):
            worker_db = SessionLocal()
            try:
                barrier_c.wait(timeout=15)
                try:
                    res = create_customer_submission(
                        worker_db,
                        CustomerCollectionSubmissionCreate(
                            customer_id=target_customer_id,
                            idempotency_key=key_c,
                            collection_date=day_c,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=target_cycle_id,
                                    amount=Decimal("1000.00"),
                                    payment_method="CASH",
                                ),
                            ],
                        ),
                        owner_id,
                    )
                    return ("OK", res)
                except ValueError as exc:
                    return ("CONFLICT", str(exc))
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures_c = [
                executor.submit(run_scenario_c, cust_a.id, cyc_a1.id),
                executor.submit(run_scenario_c, cust_b.id, cyc_b1.id),
            ]
            outcomes_c = [f.result(timeout=30) for f in futures_c]

        statuses_c = sorted(item[0] for item in outcomes_c)
        assert statuses_c == ["CONFLICT", "OK"], f"Unexpected outcomes: {outcomes_c}"
        winning_res_c = next(item[1] for item in outcomes_c if item[0] == "OK")
        losing_customer_id = (
            cust_b.id if winning_res_c["customer_id"] == cust_a.id else cust_a.id
        )

        check_db = SessionLocal()
        try:
            assert check_db.scalar(
                select(func.count(CustomerSubmissionIdempotency.id)).where(
                    CustomerSubmissionIdempotency.idempotency_key == key_c
                )
            ) == 1
            assert check_db.scalar(
                select(func.count(CollectionBatch.id)).where(
                    CollectionBatch.customer_id == losing_customer_id,
                    CollectionBatch.idempotency_key == key_c,
                )
            ) == 0
            print("[PASS] Scenario C: Cross-customer concurrent same-key enforced globally.")
        finally:
            check_db.close()

        # ---------------------------------
        # SCENARIO D: Concurrent + replay leave-only idempotency (0 batches)
        # ---------------------------------
        day_d = date.today()
        key_d = uuid4()
        barrier_d = Barrier(2)

        def run_scenario_d():
            worker_db = SessionLocal()
            try:
                barrier_d.wait(timeout=15)
                return create_customer_submission(
                    worker_db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=cust_b.id,
                        idempotency_key=key_d,
                        collection_date=day_d,
                        payments=[],
                        leave_actions=[
                            CustomerSubmissionLeaveAction(
                                account_id=acc_b1.id,
                                reason="Concurrent leave-only",
                            ),
                        ],
                    ),
                    owner_id,
                )
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures_d = [executor.submit(run_scenario_d) for _ in range(2)]
            results_d = [f.result(timeout=30) for f in futures_d]

        assert results_d[0] == results_d[1]
        assert results_d[0]["submission_type"] == "LEAVE_ONLY"
        assert results_d[0]["batch_id"] is None
        assert results_d[0]["transaction_count"] == 0
        assert results_d[0]["leave_actions"]["created_count"] == 1

        # Sequential replay check
        replay_db = SessionLocal()
        try:
            replay_d = create_customer_submission(
                replay_db,
                CustomerCollectionSubmissionCreate(
                    customer_id=cust_b.id,
                    idempotency_key=key_d,
                    collection_date=day_d,
                    payments=[],
                    leave_actions=[
                        CustomerSubmissionLeaveAction(
                            account_id=acc_b1.id,
                            reason="Concurrent leave-only",
                        ),
                    ],
                ),
                owner_id,
            )
            assert replay_d == results_d[0]
        finally:
            replay_db.close()

        check_db = SessionLocal()
        try:
            idem_rows_d = check_db.scalars(
                select(CustomerSubmissionIdempotency).where(
                    CustomerSubmissionIdempotency.idempotency_key == key_d
                )
            ).all()
            assert len(idem_rows_d) == 1
            assert idem_rows_d[0].submission_type == "LEAVE_ONLY"
            assert idem_rows_d[0].batch_id is None

            assert check_db.scalar(
                select(func.count(CollectionBatch.id)).where(
                    CollectionBatch.idempotency_key == key_d
                )
            ) == 0
            assert check_db.scalar(
                select(func.count(CollectionTransaction.id)).where(
                    CollectionTransaction.loan_cycle_id == cyc_b1.id,
                    CollectionTransaction.collection_date == day_d,
                )
            ) == 0

            leave_status_d = check_db.scalars(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cyc_b1.id,
                    DailyAccountStatus.collection_date == day_d,
                )
            ).all()
            assert len(leave_status_d) == 1
            assert leave_status_d[0].status == "LEAVE"
            assert check_db.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                    AuditLog.record_id == leave_status_d[0].id,
                )
            ) == 1
            print("[PASS] Scenario D: Leave-only concurrency & replay created 0 batches/transactions and 1 leave status.")
        finally:
            check_db.close()

        print("\nALL COMBINED SUBMISSION CONCURRENCY TESTS PASSED.")

    finally:

        # Clean up committed test records in reverse FK order.
        if customer_ids:
            cleanup_db = SessionLocal()
            try:
                batch_ids_to_delete = list(
                    cleanup_db.scalars(
                        select(CollectionBatch.id).where(
                            CollectionBatch.customer_id.in_(customer_ids)
                        )
                    ).all()
                )
                tx_ids_to_delete = (
                    list(
                        cleanup_db.scalars(
                            select(CollectionTransaction.id).where(
                                CollectionTransaction.batch_id.in_(batch_ids_to_delete)
                            )
                        ).all()
                    )
                    if batch_ids_to_delete
                    else []
                )
                status_ids_to_delete = (
                    list(
                        cleanup_db.scalars(
                            select(DailyAccountStatus.id).where(
                                DailyAccountStatus.loan_cycle_id.in_(cycle_ids)
                            )
                        ).all()
                    )
                    if cycle_ids
                    else []
                )

                audit_record_ids = (
                    batch_ids_to_delete
                    + tx_ids_to_delete
                    + status_ids_to_delete
                    + cycle_ids
                    + account_ids
                    + customer_ids
                )

                cleanup_db.execute(
                    delete(CustomerSubmissionIdempotency).where(
                        CustomerSubmissionIdempotency.customer_id.in_(customer_ids)
                    )
                )
                if audit_record_ids:
                    cleanup_db.execute(
                        delete(AuditLog).where(
                            AuditLog.record_id.in_(audit_record_ids)
                        )
                    )
                if status_ids_to_delete:
                    cleanup_db.execute(
                        delete(DailyAccountStatus).where(
                            DailyAccountStatus.id.in_(status_ids_to_delete)
                        )
                    )
                if tx_ids_to_delete:
                    cleanup_db.execute(
                        delete(CollectionTransaction).where(
                            CollectionTransaction.id.in_(tx_ids_to_delete)
                        )
                    )
                if batch_ids_to_delete:
                    cleanup_db.execute(
                        delete(CollectionBatch).where(
                            CollectionBatch.id.in_(batch_ids_to_delete)
                        )
                    )
                if cycle_ids:
                    cleanup_db.execute(
                        delete(LoanCycle).where(
                            LoanCycle.id.in_(cycle_ids)
                        )
                    )
                if account_ids:
                    cleanup_db.execute(
                        delete(Account).where(
                            Account.id.in_(account_ids)
                        )
                    )
                cleanup_db.execute(
                    delete(Customer).where(
                        Customer.id.in_(customer_ids)
                    )
                )
                cleanup_db.commit()
                print("\n[INFO] Concurrency test records cleaned up.")
            except Exception:
                cleanup_db.rollback()
                raise
            finally:
                cleanup_db.close()

            verification_db = SessionLocal()
            try:
                assert verification_db.scalar(
                    select(func.count(CustomerSubmissionIdempotency.id)).where(
                        CustomerSubmissionIdempotency.customer_id.in_(customer_ids)
                    )
                ) == 0
                assert verification_db.scalar(
                    select(func.count(CollectionBatch.id)).where(
                        CollectionBatch.customer_id.in_(customer_ids)
                    )
                ) == 0
                assert verification_db.scalar(
                    select(func.count(Account.id)).where(
                        Account.customer_id.in_(customer_ids)
                    )
                ) == 0
                assert verification_db.scalar(
                    select(func.count(Customer.id)).where(
                        Customer.id.in_(customer_ids)
                    )
                ) == 0
                print("[PASS] Concurrency test database cleanup verified.")
            finally:
                verification_db.close()


def test_complete_financial_summary_and_historical_cycle_metrics():
    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine, SessionLocal
    from app.models.owner import Owner
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.audit_log import AuditLog
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.collection_transaction import CollectionTransaction

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate, LoanCycleRenewalCreate
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
        CollectionCorrectionCreate,
    )

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account, get_account_details
    from app.services.leave_service import mark_account_leave
    from app.services.collection_service import create_collection_batch
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )
    from app.services.loan_cycle_service import process_account_closure
    from app.services.collection_financial_service import (
        get_effective_leave_days,
        get_historical_leave_days,
    )

    print("\n====================================================")
    print(" COMPLETE FINANCIAL SUMMARY & HISTORICAL METRICS TEST")
    print("====================================================\n")

    customer_id = None
    account_0_id = None
    account_1_id = None

    with engine.connect() as connection:
        outer_transaction = connection.begin()
        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:
            owner = db.scalar(
                select(Owner).where(Owner.is_active.is_(True)).limit(1)
            )
            assert owner is not None

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Complete Financial Metrics Customer",
                    mobile_number=(
                        "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )
            customer_id = customer.id
            today = date.today()

            # 1 & 4 & 13: Account disbursed TODAY (elapsed=0, beyond=0, leaves=0, incomplete)
            acc_day0 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("50000.00"),
                        duration_days=50,
                        interest_rate=0,
                        disbursement_date=today,
                    ),
                ),
                owner.id,
            )
            account_0_id = acc_day0.id

            details_day0 = get_account_details(db, acc_day0.id)
            assert details_day0 is not None
            s0 = details_day0.financial_summary
            assert s0 is not None
            assert s0.actual_elapsed_days == 0
            assert s0.actual_remaining_days == 50
            assert s0.days_beyond_duration == 0
            assert s0.total_leave_days == 0
            assert s0.actual_completion_date is None
            assert s0.actual_repayment_duration_days is None

            dumped_day0 = s0.model_dump(mode="json")
            assert dumped_day0["actual_elapsed_days"] == 0
            assert dumped_day0["days_beyond_duration"] == 0
            assert dumped_day0["total_leave_days"] == 0
            print("[PASS] Day-0 elapsed, zero values & JSON serialization verified.")

            # 2 & 3: Account disbursed 117 days ago, duration 100 -> elapsed=117, beyond=17
            disbursement_117 = today - timedelta(days=117)
            acc = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("100000.00"),
                        duration_days=100,
                        interest_rate=0,
                        disbursement_date=disbursement_117,
                    ),
                ),
                owner.id,
            )
            account_1_id = acc.id
            cycle1 = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == acc.id,
                    LoanCycle.cycle_number == 1,
                )
            )
            assert cycle1 is not None

            details_unpaid = get_account_details(db, acc.id)
            su = details_unpaid.financial_summary
            assert su is not None
            assert su.actual_elapsed_days == 117
            assert su.actual_remaining_days == 0
            assert su.days_beyond_duration == 17
            assert su.actual_completion_date is None
            assert su.actual_repayment_duration_days is None
            print("[PASS] 117-day elapsed & 17 days beyond duration verified.")

            # 5 & 6: Mark 3 Leave dates, override 1 via payment -> final effective Leave = 2
            leave_d1 = disbursement_117 + timedelta(days=5)
            leave_d2 = disbursement_117 + timedelta(days=6)
            leave_d3 = disbursement_117 + timedelta(days=7)
            pay_d1 = disbursement_117 + timedelta(days=10)
            pay_d2 = disbursement_117 + timedelta(days=110)

            for ld in (leave_d1, leave_d2, leave_d3):
                mark_account_leave(
                    db,
                    account_id=acc.id,
                    collection_date=ld,
                    marked_by=owner.id,
                    reason="Cycle 1 leave",
                )

            assert get_effective_leave_days(db, cycle1.id) == 3

            # Override leave_d2 by direct payment
            create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=leave_d2,
                    confirm_leave_override=True,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle1.id,
                            amount=Decimal("20000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )

            assert get_effective_leave_days(db, cycle1.id) == 2
            assert get_historical_leave_days(db, cycle1.id) == 3

            # 7: Leave count after payment correction (move pay onto leave_d3 -> only leave_d1 remains LEAVE)
            batch_pay1 = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=pay_d1,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle1.id,
                            amount=Decimal("30000.00"),
                            payment_method="UPI",
                        )
                    ],
                ),
                owner.id,
            )
            tx_to_move = batch_pay1.transactions[0]

            correct_collection_transaction(
                db,
                transaction_id=tx_to_move.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("30000.00"),
                    payment_method="UPI",
                    collection_date=leave_d3,
                    reason="Move payment to date 3",
                    confirm_leave_override=True,
                ),
                corrected_by=owner.id,
            )

            # Final statuses: leave_d1=LEAVE, leave_d2=COLLECTED, leave_d3=COLLECTED, pay_d1=UNMARKED
            assert get_effective_leave_days(db, cycle1.id) == 1
            assert get_historical_leave_days(db, cycle1.id) == 3
            assert (
                db.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                        AuditLog.action == "LEAVE_MARKED",
                        AuditLog.new_values["loan_cycle_id"].astext == str(cycle1.id),
                    )
                )
                == 3
            )
            print("[PASS] Effective Leave count excludes overrides & corrections while preserving AuditLog.")

            # 8 & 10: Complete remaining Rs 50,000, then correct completion date later (day 110 -> day 112)
            batch_final = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=pay_d2,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle1.id,
                            amount=Decimal("50000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            details_done = get_account_details(db, acc.id)
            assert details_done.financial_summary.actual_completion_date == pay_d2
            assert details_done.financial_summary.actual_repayment_duration_days == 110
            assert details_done.financial_summary.total_leave_days == 1

            corrected_completion = disbursement_117 + timedelta(days=112)
            correct_collection_transaction(
                db,
                transaction_id=batch_final.transactions[0].id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("50000.00"),
                    payment_method="UPI",
                    collection_date=corrected_completion,
                    reason="Actual handover was day 112",
                ),
                corrected_by=owner.id,
            )

            details_corr = get_account_details(db, acc.id)
            assert (
                details_corr.financial_summary.actual_completion_date
                == corrected_completion
            )
            assert (
                details_corr.financial_summary.actual_repayment_duration_days == 112
            )
            print("[PASS] Active completion date & duration update accurately after correction.")

            # 11, 12, 14: Renew into Cycle 2 (disbursed 2 days ago) with 1 Leave on Cycle 2
            cycle2_disbursement = today - timedelta(days=2)
            process_account_closure(
                db,
                account_id=acc.id,
                closure_type="RENEWED",
                modified_by=owner.id,
                notes="Renew after completion",
                renewal_data=LoanCycleRenewalCreate(
                    disbursement_date=cycle2_disbursement,
                    disbursement_method="CASH",
                ),
            )

            cycle2 = db.scalar(
                select(LoanCycle).where(
                    LoanCycle.account_id == acc.id,
                    LoanCycle.cycle_number == 2,
                )
            )
            assert cycle2 is not None

            # Mark 1 leave on Cycle 2, completely isolated from Cycle 1
            mark_account_leave(
                db,
                account_id=acc.id,
                collection_date=today - timedelta(days=1),
                marked_by=owner.id,
                reason="Cycle 2 leave",
            )

            details_renewed = get_account_details(db, acc.id)
            assert details_renewed.current_loan_cycle.id == cycle2.id
            assert details_renewed.financial_summary.actual_elapsed_days == 2
            assert details_renewed.financial_summary.days_beyond_duration == 0
            assert details_renewed.financial_summary.total_leave_days == 1
            assert details_renewed.financial_summary.actual_completion_date is None
            assert details_renewed.financial_summary.actual_repayment_duration_days is None

            # Check Cycle 1 historical summary inside loan_cycle_history
            assert len(details_renewed.loan_cycle_history) == 2
            hist1 = details_renewed.loan_cycle_history[0]
            assert hist1.loan_cycle.id == cycle1.id
            assert hist1.closure is not None
            assert hist1.closure.closure_type == "RENEWED"
            assert hist1.closure.closure_date == today
            assert hist1.financial_summary is not None
            assert hist1.financial_summary.total_collected == Decimal("100000.00")
            assert hist1.financial_summary.outstanding_principal == Decimal("0.00")
            assert hist1.financial_summary.total_leave_days == 1
            assert hist1.financial_summary.actual_completion_date == corrected_completion
            assert hist1.financial_summary.actual_repayment_duration_days == 112
            # Must use completion date (112), NOT today's date (117)!
            assert hist1.financial_summary.actual_elapsed_days == 112
            assert hist1.financial_summary.days_beyond_duration == 12
            print("[PASS] Historical renewed cycle metrics isolated and do not use today's date.")

            # Exceptional post-closure correction reducing Cycle 1 collected below principal -> preserves outstanding & sets completion None
            replacement_tx_c1 = db.scalar(
                select(CollectionTransaction).where(
                    CollectionTransaction.loan_cycle_id == cycle1.id,
                    CollectionTransaction.collection_date == corrected_completion,
                )
            )
            correct_collection_transaction(
                db,
                transaction_id=replacement_tx_c1.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("40000.00"),
                    payment_method="CASH",
                    collection_date=corrected_completion,
                    reason="Historical adjustment leaving balance",
                ),
                corrected_by=owner.id,
            )

            details_after_hist_adj = get_account_details(db, acc.id)
            hist1_adj = details_after_hist_adj.loan_cycle_history[0]
            assert hist1_adj.financial_summary.total_collected == Decimal("90000.00")
            assert hist1_adj.financial_summary.outstanding_principal == Decimal("10000.00")
            assert hist1_adj.financial_summary.actual_completion_date is None
            assert hist1_adj.financial_summary.actual_repayment_duration_days is None
            # Falls back to closure_date - disbursement_date (117 days), never date.today() blindly
            assert hist1_adj.financial_summary.actual_elapsed_days == (
                hist1_adj.closure.closure_date - cycle1.disbursement_date
            ).days
            assert details_after_hist_adj.financial_summary.total_leave_days == 1
            print("[PASS] Incomplete historical cycle preserves outstanding balance and returns null completion.")

            # Verify permanently closed account (account disbursed 5 days ago) clears financial_summary & keeps history
            closed_disbursement = today - timedelta(days=5)
            acc_closed = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("20000.00"),
                        duration_days=20,
                        interest_rate=0,
                        disbursement_date=closed_disbursement,
                    ),
                ),
                owner.id,
            )
            details_for_close = get_account_details(db, acc_closed.id)
            create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=today,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=details_for_close.current_loan_cycle.id,
                            amount=Decimal("20000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            process_account_closure(
                db,
                account_id=acc_closed.id,
                closure_type="COMPLETELY_CLOSED",
                modified_by=owner.id,
                notes="Full payoff",
            )
            details_closed = get_account_details(db, acc_closed.id)
            assert details_closed.account.status == "CLOSED"
            assert details_closed.current_loan_cycle is None
            assert details_closed.financial_summary is None
            assert len(details_closed.loan_cycle_history) == 1
            h0 = details_closed.loan_cycle_history[0]
            assert h0.closure.closure_type == "COMPLETELY_CLOSED"
            assert h0.financial_summary.total_collected == Decimal("20000.00")
            assert h0.financial_summary.outstanding_principal == Decimal("0.00")
            assert h0.financial_summary.total_leave_days == 0
            assert h0.financial_summary.actual_completion_date == today
            assert h0.financial_summary.actual_repayment_duration_days == 5
            assert h0.financial_summary.actual_elapsed_days == 5
            assert h0.financial_summary.days_beyond_duration == 0
            print("[PASS] Permanently closed account keeps historical metrics with null active summary.")

            print("\nALL COMPLETE FINANCIAL SUMMARY & HISTORICAL METRICS TESTS PASSED.")

        finally:
            db.close()
            outer_transaction.rollback()
            print("\n[INFO] Financial summary test transaction rolled back.")


def _cleanup_committed_collection_test_records(
    *,
    customer_ids: list,
    account_ids: list,
    cycle_ids: list,
    label: str,
):
    """
    Delete committed concurrency-test records in reverse FK order
    and verify complete removal.
    """

    if not customer_ids:
        return

    from sqlalchemy import delete, func, or_, select

    from app.db.database import SessionLocal
    from app.models.customer import Customer
    from app.models.account import Account
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )
    from app.models.collection_transaction_leave_conversion import (
        CollectionTransactionLeaveConversion,
    )
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    cleanup_db = SessionLocal()
    captured_tx_ids = []
    captured_audit_record_ids = []
    effective_cycle_ids = list(cycle_ids)
    try:
        discovered_cycle_ids = (
            list(
                cleanup_db.scalars(
                    select(LoanCycle.id).where(
                        LoanCycle.account_id.in_(account_ids)
                    )
                ).all()
            )
            if account_ids
            else []
        )
        effective_cycle_ids = list(
            dict.fromkeys(list(cycle_ids) + discovered_cycle_ids)
        )

        batch_ids_to_delete = list(
            cleanup_db.scalars(
                select(CollectionBatch.id).where(
                    CollectionBatch.customer_id.in_(customer_ids)
                )
            ).all()
        )
        tx_filters = []
        if batch_ids_to_delete:
            tx_filters.append(
                CollectionTransaction.batch_id.in_(batch_ids_to_delete)
            )
        if effective_cycle_ids:
            tx_filters.append(
                CollectionTransaction.loan_cycle_id.in_(effective_cycle_ids)
            )
        tx_ids_to_delete = (
            list(
                cleanup_db.scalars(
                    select(CollectionTransaction.id).where(or_(*tx_filters))
                ).all()
            )
            if tx_filters
            else []
        )
        correction_ids_to_delete = (
            list(
                cleanup_db.scalars(
                    select(CollectionTransactionCorrection.id).where(
                        CollectionTransactionCorrection.original_transaction_id.in_(
                            tx_ids_to_delete
                        )
                        | CollectionTransactionCorrection.replacement_transaction_id.in_(
                            tx_ids_to_delete
                        )
                    )
                ).all()
            )
            if tx_ids_to_delete
            else []
        )
        leave_conv_ids_to_delete = (
            list(
                cleanup_db.scalars(
                    select(CollectionTransactionLeaveConversion.id).where(
                        CollectionTransactionLeaveConversion.original_transaction_id.in_(
                            tx_ids_to_delete
                        )
                    )
                ).all()
            )
            if tx_ids_to_delete
            else []
        )
        status_ids_to_delete = (
            list(
                cleanup_db.scalars(
                    select(DailyAccountStatus.id).where(
                        DailyAccountStatus.loan_cycle_id.in_(
                            effective_cycle_ids
                        )
                    )
                ).all()
            )
            if effective_cycle_ids
            else []
        )

        cycle_id_strs = [str(cid) for cid in effective_cycle_ids]
        deleted_status_record_ids = (
            list(
                cleanup_db.scalars(
                    select(AuditLog.record_id).where(
                        AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                        or_(
                            AuditLog.new_values["loan_cycle_id"].astext.in_(
                                cycle_id_strs
                            ),
                            AuditLog.old_values["loan_cycle_id"].astext.in_(
                                cycle_id_strs
                            ),
                        ),
                    )
                ).all()
            )
            if cycle_id_strs
            else []
        )

        audit_record_ids = list(
            dict.fromkeys(
                batch_ids_to_delete
                + tx_ids_to_delete
                + correction_ids_to_delete
                + leave_conv_ids_to_delete
                + status_ids_to_delete
                + deleted_status_record_ids
                + effective_cycle_ids
                + account_ids
                + customer_ids
            )
        )

        captured_tx_ids = list(tx_ids_to_delete)
        captured_audit_record_ids = list(audit_record_ids)
        captured_cycle_id_strs = list(cycle_id_strs)

        cleanup_db.execute(
            delete(CustomerSubmissionIdempotency).where(
                CustomerSubmissionIdempotency.customer_id.in_(customer_ids)
            )
        )
        if audit_record_ids:
            cleanup_db.execute(
                delete(AuditLog).where(
                    AuditLog.record_id.in_(audit_record_ids)
                )
            )
        if correction_ids_to_delete:
            cleanup_db.execute(
                delete(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.id.in_(
                        correction_ids_to_delete
                    )
                )
            )
        if leave_conv_ids_to_delete:
            cleanup_db.execute(
                delete(CollectionTransactionLeaveConversion).where(
                    CollectionTransactionLeaveConversion.id.in_(
                        leave_conv_ids_to_delete
                    )
                )
            )
        if status_ids_to_delete:
            cleanup_db.execute(
                delete(DailyAccountStatus).where(
                    DailyAccountStatus.id.in_(status_ids_to_delete)
                )
            )
        if tx_ids_to_delete:
            cleanup_db.execute(
                delete(CollectionTransaction).where(
                    CollectionTransaction.id.in_(tx_ids_to_delete)
                )
            )
        if batch_ids_to_delete:
            cleanup_db.execute(
                delete(CollectionBatch).where(
                    CollectionBatch.id.in_(batch_ids_to_delete)
                )
            )
        if effective_cycle_ids:
            cleanup_db.execute(
                delete(LoanCycle).where(
                    LoanCycle.id.in_(effective_cycle_ids)
                )
            )
        if account_ids:
            cleanup_db.execute(
                delete(Account).where(
                    Account.id.in_(account_ids)
                )
            )
        cleanup_db.execute(
            delete(Customer).where(
                Customer.id.in_(customer_ids)
            )
        )
        cleanup_db.commit()
        print(f"\n[INFO] {label} test records cleaned up.")
    except Exception:
        cleanup_db.rollback()
        raise
    finally:
        cleanup_db.close()

    verification_db = SessionLocal()
    try:
        if captured_audit_record_ids:
            assert verification_db.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.record_id.in_(captured_audit_record_ids)
                )
            ) == 0
        if captured_cycle_id_strs:
            assert verification_db.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                    or_(
                        AuditLog.new_values["loan_cycle_id"].astext.in_(
                            captured_cycle_id_strs
                        ),
                        AuditLog.old_values["loan_cycle_id"].astext.in_(
                            captured_cycle_id_strs
                        ),
                    ),
                )
            ) == 0
        if captured_tx_ids:
            assert verification_db.scalar(
                select(func.count(CollectionTransactionCorrection.id)).where(
                    CollectionTransactionCorrection.original_transaction_id.in_(
                        captured_tx_ids
                    )
                    | CollectionTransactionCorrection.replacement_transaction_id.in_(
                        captured_tx_ids
                    )
                )
            ) == 0
            assert verification_db.scalar(
                select(func.count(CollectionTransactionLeaveConversion.id)).where(
                    CollectionTransactionLeaveConversion.original_transaction_id.in_(
                        captured_tx_ids
                    )
                )
            ) == 0
        assert verification_db.scalar(
            select(func.count(CustomerSubmissionIdempotency.id)).where(
                CustomerSubmissionIdempotency.customer_id.in_(customer_ids)
            )
        ) == 0
        assert verification_db.scalar(
            select(func.count(CollectionBatch.id)).where(
                CollectionBatch.customer_id.in_(customer_ids)
            )
        ) == 0
        if effective_cycle_ids:
            assert verification_db.scalar(
                select(func.count(CollectionTransaction.id)).where(
                    CollectionTransaction.loan_cycle_id.in_(
                        effective_cycle_ids
                    )
                )
            ) == 0
            assert verification_db.scalar(
                select(func.count(DailyAccountStatus.id)).where(
                    DailyAccountStatus.loan_cycle_id.in_(effective_cycle_ids)
                )
            ) == 0
        assert verification_db.scalar(
            select(func.count(Account.id)).where(
                Account.customer_id.in_(customer_ids)
            )
        ) == 0
        assert verification_db.scalar(
            select(func.count(Customer.id)).where(
                Customer.id.in_(customer_ids)
            )
        ) == 0
        print(f"[PASS] {label} database cleanup verified.")
    finally:
        verification_db.close()


def _create_isolated_concurrency_customer_and_cycle(
    *,
    name_prefix: str,
    disbursement_days_ago: int,
    principal: Decimal,
    duration_days: int,
    customer_ids: list,
    account_ids: list,
    cycle_ids: list,
):
    from datetime import date, timedelta
    from uuid import uuid4
    from sqlalchemy import select

    from app.db.database import SessionLocal
    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.services.customer_service import create_customer
    from app.services.account_service import create_account

    setup_db = SessionLocal()
    try:
        owner = setup_db.scalar(
            select(Owner).where(Owner.is_active.is_(True)).limit(1)
        )
        assert owner is not None
        mobile = "9" + str(uuid4().int % 1_000_000_000).zfill(9)
        cust = create_customer(
            setup_db,
            CustomerCreate(
                full_name=f"{name_prefix} {mobile}",
                mobile_number=mobile,
                area="Chennai",
            ),
            owner.id,
        )
        customer_ids.append(cust.id)

        acc = create_account(
            setup_db,
            AccountCreate(
                customer_id=cust.id,
                assignment_method="AUTO",
                initial_loan=LoanCycleCreate(
                    principal_amount=principal,
                    duration_days=duration_days,
                    interest_rate=0,
                    disbursement_date=date.today()
                    - timedelta(days=disbursement_days_ago),
                ),
            ),
            owner.id,
        )
        account_ids.append(acc.id)

        cycle = setup_db.scalar(
            select(LoanCycle).where(
                LoanCycle.account_id == acc.id,
                LoanCycle.status == "ACTIVE",
            )
        )
        assert cycle is not None
        cycle_ids.append(cycle.id)
        return owner.id, cust.id, acc.id, cycle.id
    finally:
        setup_db.close()


def test_concurrent_legitimate_same_day_payments():
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date, timedelta
    from decimal import Decimal
    from threading import Barrier
    from uuid import uuid4

    from sqlalchemy import func, select

    from app.db.database import SessionLocal
    from app.models.audit_log import AuditLog
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.schemas.collection import (
        CollectionPaymentCreate,
        CustomerCollectionSubmissionCreate,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_service import create_customer_submission

    print("\n====================================================")
    print(" CONCURRENCY TEST 1: SAME-DAY LEGITIMATE PAYMENTS")
    print("====================================================\n")

    customer_ids = []
    account_ids = []
    cycle_ids = []

    try:
        owner_id, cust_id, _acc_id, cycle_id = (
            _create_isolated_concurrency_customer_and_cycle(
                name_prefix="Concurrent Legit Pay",
                disbursement_days_ago=5,
                principal=Decimal("100000.00"),
                duration_days=100,
                customer_ids=customer_ids,
                account_ids=account_ids,
                cycle_ids=cycle_ids,
            )
        )

        target_date = date.today() - timedelta(days=2)
        key_a = uuid4()
        key_b = uuid4()
        barrier = Barrier(2)

        def submit_worker(amount_value, method_value, key_value):
            worker_db = SessionLocal()
            try:
                barrier.wait(timeout=15)
                return create_customer_submission(
                    worker_db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=cust_id,
                        idempotency_key=key_value,
                        collection_date=target_date,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cycle_id,
                                amount=amount_value,
                                payment_method=method_value,
                            ),
                        ],
                    ),
                    owner_id,
                )
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(
                    submit_worker,
                    Decimal("1000.00"),
                    "CASH",
                    key_a,
                ),
                executor.submit(
                    submit_worker,
                    Decimal("2000.00"),
                    "UPI",
                    key_b,
                ),
            ]
            results = [future.result(timeout=30) for future in futures]

        assert all(res["success"] is True for res in results)
        assert results[0]["batch_id"] is not None
        assert results[1]["batch_id"] is not None
        assert results[0]["batch_id"] != results[1]["batch_id"]

        check_db = SessionLocal()
        try:
            batches = check_db.scalars(
                select(CollectionBatch).where(
                    CollectionBatch.customer_id == cust_id
                )
            ).all()
            assert len(batches) == 2

            transactions = check_db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.loan_cycle_id == cycle_id,
                    CollectionTransaction.collection_date == target_date,
                )
            ).all()
            assert len(transactions) == 2
            assert sorted(tx.amount for tx in transactions) == [
                Decimal("1000.00"),
                Decimal("2000.00"),
            ]

            statuses = check_db.scalars(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id,
                    DailyAccountStatus.collection_date == target_date,
                )
            ).all()
            assert len(statuses) == 1
            assert statuses[0].status == "COLLECTED"

            assert (
                get_effective_total_collected(check_db, cycle_id)
                == Decimal("3000.00")
            )
            assert (
                check_db.scalar(
                    select(func.count(CustomerSubmissionIdempotency.id)).where(
                        CustomerSubmissionIdempotency.idempotency_key.in_(
                            [key_a, key_b]
                        )
                    )
                )
                == 2
            )
            assert (
                check_db.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.record_type == "COLLECTION_BATCH",
                        AuditLog.record_id.in_([b.id for b in batches]),
                    )
                )
                == 2
            )
            assert (
                check_db.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.record_type == "COLLECTION_TRANSACTION",
                        AuditLog.record_id.in_([tx.id for tx in transactions]),
                    )
                )
                == 2
            )
            assert (
                check_db.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                        AuditLog.record_id == statuses[0].id,
                    )
                )
                == 1
            )
            print("[PASS] Concurrent different-key same-day payments succeeded without duplicates.")
        finally:
            check_db.close()

    finally:
        _cleanup_committed_collection_test_records(
            customer_ids=customer_ids,
            account_ids=account_ids,
            cycle_ids=cycle_ids,
            label="Concurrent legitimate payments",
        )


def test_concurrent_overpayment_prevention():
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date, timedelta
    from decimal import Decimal
    from threading import Barrier
    from uuid import uuid4

    from sqlalchemy import func, select

    from app.db.database import SessionLocal
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.schemas.collection import (
        CollectionPaymentCreate,
        CustomerCollectionSubmissionCreate,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_service import create_customer_submission

    print("\n====================================================")
    print(" CONCURRENCY TEST 2: OVERPAYMENT PREVENTION")
    print("====================================================\n")

    customer_ids = []
    account_ids = []
    cycle_ids = []

    try:
        owner_id, cust_id, _acc_id, cycle_id = (
            _create_isolated_concurrency_customer_and_cycle(
                name_prefix="Concurrent Overpay",
                disbursement_days_ago=5,
                principal=Decimal("100000.00"),
                duration_days=100,
                customer_ids=customer_ids,
                account_ids=account_ids,
                cycle_ids=cycle_ids,
            )
        )

        target_date = date.today() - timedelta(days=1)
        key_a = uuid4()
        key_b = uuid4()
        barrier = Barrier(2)

        def submit_worker(method_value, key_value):
            worker_db = SessionLocal()
            try:
                barrier.wait(timeout=15)
                try:
                    res = create_customer_submission(
                        worker_db,
                        CustomerCollectionSubmissionCreate(
                            customer_id=cust_id,
                            idempotency_key=key_value,
                            collection_date=target_date,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=cycle_id,
                                    amount=Decimal("60000.00"),
                                    payment_method=method_value,
                                ),
                            ],
                        ),
                        owner_id,
                    )
                    return ("OK", key_value, res)
                except ValueError as exc:
                    return ("REJECTED", key_value, str(exc))
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(submit_worker, "CASH", key_a),
                executor.submit(submit_worker, "UPI", key_b),
            ]
            outcomes = [future.result(timeout=30) for future in futures]

        statuses = sorted(item[0] for item in outcomes)
        assert statuses == ["OK", "REJECTED"], f"Unexpected outcomes: {outcomes}"

        winning_outcome = next(item for item in outcomes if item[0] == "OK")
        rejected_outcome = next(
            item for item in outcomes if item[0] == "REJECTED"
        )
        assert "exceeds outstanding balance" in rejected_outcome[2]

        check_db = SessionLocal()
        try:
            batches = check_db.scalars(
                select(CollectionBatch).where(
                    CollectionBatch.customer_id == cust_id
                )
            ).all()
            assert len(batches) == 1
            assert batches[0].idempotency_key == winning_outcome[1]

            transactions = check_db.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.loan_cycle_id == cycle_id
                )
            ).all()
            assert len(transactions) == 1
            assert transactions[0].amount == Decimal("60000.00")

            total_collected = get_effective_total_collected(check_db, cycle_id)
            assert total_collected == Decimal("60000.00")
            assert Decimal("100000.00") - total_collected == Decimal("40000.00")

            assert (
                check_db.scalar(
                    select(func.count(DailyAccountStatus.id)).where(
                        DailyAccountStatus.loan_cycle_id == cycle_id,
                        DailyAccountStatus.collection_date == target_date,
                        DailyAccountStatus.status == "COLLECTED",
                    )
                )
                == 1
            )
            assert (
                check_db.scalar(
                    select(func.count(CustomerSubmissionIdempotency.id)).where(
                        CustomerSubmissionIdempotency.idempotency_key
                        == rejected_outcome[1]
                    )
                )
                == 0
            )
            print("[PASS] Concurrent overpayment race allowed 1 payment (60,000) and cleanly rolled back loser.")
        finally:
            check_db.close()

    finally:
        _cleanup_committed_collection_test_records(
            customer_ids=customer_ids,
            account_ids=account_ids,
            cycle_ids=cycle_ids,
            label="Concurrent overpayment prevention",
        )


def test_concurrent_payment_versus_correction():
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date, timedelta
    from decimal import Decimal
    from threading import Barrier
    from uuid import uuid4

    from sqlalchemy import exists, func, select

    from app.db.database import SessionLocal
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )
    from app.models.collection_transaction_leave_conversion import (
        CollectionTransactionLeaveConversion,
    )
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.schemas.collection import (
        CollectionCorrectionCreate,
        CollectionPaymentCreate,
        CustomerCollectionSubmissionCreate,
    )
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_service import create_customer_submission

    print("\n====================================================")
    print(" CONCURRENCY TEST 3: PAYMENT VS CORRECTION")
    print("====================================================\n")

    customer_ids = []
    account_ids = []
    cycle_ids = []

    try:
        # Sub-test A: Concurrent valid normal payment + correction (both serialize cleanly)
        owner_id_a, cust_id_a, _acc_a, cycle_id_a = (
            _create_isolated_concurrency_customer_and_cycle(
                name_prefix="Concurrent PayVsCorr A",
                disbursement_days_ago=10,
                principal=Decimal("100000.00"),
                duration_days=100,
                customer_ids=customer_ids,
                account_ids=account_ids,
                cycle_ids=cycle_ids,
            )
        )

        day_initial_a = date.today() - timedelta(days=4)
        day_corrected_a = date.today() - timedelta(days=3)
        day_payment_a = date.today() - timedelta(days=2)

        seed_db_a = SessionLocal()
        try:
            seed_res_a = create_customer_submission(
                seed_db_a,
                CustomerCollectionSubmissionCreate(
                    customer_id=cust_id_a,
                    idempotency_key=uuid4(),
                    collection_date=day_initial_a,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_id_a,
                            amount=Decimal("60000.00"),
                            payment_method="CASH",
                        ),
                    ],
                ),
                owner_id_a,
            )
            tx_to_correct_a = seed_res_a["transactions"][0]["id"]
        finally:
            seed_db_a.close()

        barrier_a = Barrier(2)

        def worker_payment_a():
            worker_db = SessionLocal()
            try:
                barrier_a.wait(timeout=15)
                return create_customer_submission(
                    worker_db,
                    CustomerCollectionSubmissionCreate(
                        customer_id=cust_id_a,
                        idempotency_key=uuid4(),
                        collection_date=day_payment_a,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cycle_id_a,
                                amount=Decimal("20000.00"),
                                payment_method="UPI",
                            ),
                        ],
                    ),
                    owner_id_a,
                )
            finally:
                worker_db.close()

        def worker_correction_a():
            worker_db = SessionLocal()
            try:
                barrier_a.wait(timeout=15)
                return correct_collection_transaction(
                    worker_db,
                    transaction_id=tx_to_correct_a,
                    correction_data=CollectionCorrectionCreate(
                        amount=Decimal("70000.00"),
                        payment_method="CASH",
                        collection_date=day_corrected_a,
                        reason="Concurrent valid correction",
                    ),
                    corrected_by=owner_id_a,
                )
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f_pay = executor.submit(worker_payment_a)
            f_corr = executor.submit(worker_correction_a)
            res_pay_a = f_pay.result(timeout=30)
            res_corr_a = f_corr.result(timeout=30)

        assert res_pay_a["success"] is True
        assert res_corr_a is not None

        check_db_a = SessionLocal()
        try:
            total_a = get_effective_total_collected(check_db_a, cycle_id_a)
            assert total_a == Decimal("90000.00")
            assert total_a <= Decimal("100000.00")

            corr_link_a = check_db_a.scalar(
                select(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.original_transaction_id
                    == tx_to_correct_a
                )
            )
            assert corr_link_a is not None

            statuses_a = {
                s.collection_date: s.status
                for s in check_db_a.scalars(
                    select(DailyAccountStatus).where(
                        DailyAccountStatus.loan_cycle_id == cycle_id_a
                    )
                ).all()
            }
            assert statuses_a.get(day_initial_a) is None
            assert statuses_a.get(day_corrected_a) == "COLLECTED"
            assert statuses_a.get(day_payment_a) == "COLLECTED"
            print("[PASS] Sub-test A: Concurrent valid payment + correction serialized cleanly (effective = 90,000).")
        finally:
            check_db_a.close()

        # Sub-test B: Mutually exclusive race near principal cap (50k + 40k vs 50k->70k)
        owner_id_b, cust_id_b, _acc_b, cycle_id_b = (
            _create_isolated_concurrency_customer_and_cycle(
                name_prefix="Concurrent PayVsCorr B",
                disbursement_days_ago=10,
                principal=Decimal("100000.00"),
                duration_days=100,
                customer_ids=customer_ids,
                account_ids=account_ids,
                cycle_ids=cycle_ids,
            )
        )

        day_initial_b = date.today() - timedelta(days=4)
        day_corrected_b = date.today() - timedelta(days=3)
        day_payment_b = date.today() - timedelta(days=2)
        pay_key_b = uuid4()

        seed_db_b = SessionLocal()
        try:
            seed_res_b = create_customer_submission(
                seed_db_b,
                CustomerCollectionSubmissionCreate(
                    customer_id=cust_id_b,
                    idempotency_key=uuid4(),
                    collection_date=day_initial_b,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_id_b,
                            amount=Decimal("50000.00"),
                            payment_method="CASH",
                        ),
                    ],
                ),
                owner_id_b,
            )
            tx_to_correct_b = seed_res_b["transactions"][0]["id"]
        finally:
            seed_db_b.close()

        barrier_b = Barrier(2)

        def worker_payment_b():
            worker_db = SessionLocal()
            try:
                barrier_b.wait(timeout=15)
                try:
                    res = create_customer_submission(
                        worker_db,
                        CustomerCollectionSubmissionCreate(
                            customer_id=cust_id_b,
                            idempotency_key=pay_key_b,
                            collection_date=day_payment_b,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=cycle_id_b,
                                    amount=Decimal("40000.00"),
                                    payment_method="UPI",
                                ),
                            ],
                        ),
                        owner_id_b,
                    )
                    return ("PAYMENT_OK", res)
                except ValueError as exc:
                    return ("PAYMENT_REJECTED", str(exc))
            finally:
                worker_db.close()

        def worker_correction_b():
            worker_db = SessionLocal()
            try:
                barrier_b.wait(timeout=15)
                try:
                    res = correct_collection_transaction(
                        worker_db,
                        transaction_id=tx_to_correct_b,
                        correction_data=CollectionCorrectionCreate(
                            amount=Decimal("70000.00"),
                            payment_method="CASH",
                            collection_date=day_corrected_b,
                            reason="Concurrent correction near principal cap",
                        ),
                        corrected_by=owner_id_b,
                    )
                    return ("CORRECTION_OK", res)
                except ValueError as exc:
                    return ("CORRECTION_REJECTED", str(exc))
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f_pay_b = executor.submit(worker_payment_b)
            f_corr_b = executor.submit(worker_correction_b)
            out_pay_b = f_pay_b.result(timeout=30)
            out_corr_b = f_corr_b.result(timeout=30)

        pair = sorted([out_pay_b[0], out_corr_b[0]])
        assert pair in (
            ["CORRECTION_REJECTED", "PAYMENT_OK"],
            ["CORRECTION_OK", "PAYMENT_REJECTED"],
        ), f"Unexpected outcomes: {out_pay_b}, {out_corr_b}"

        check_db_b = SessionLocal()
        try:
            total_b = get_effective_total_collected(check_db_b, cycle_id_b)
            assert total_b <= Decimal("100000.00")

            superseded_b = exists(
                select(1).where(
                    CollectionTransactionCorrection.original_transaction_id
                    == CollectionTransaction.id
                )
            )
            effective_txs_b = check_db_b.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.loan_cycle_id == cycle_id_b,
                    ~superseded_b,
                )
            ).all()
            corr_records_b = check_db_b.scalars(
                select(CollectionTransactionCorrection).where(
                    CollectionTransactionCorrection.original_transaction_id
                    == tx_to_correct_b
                )
            ).all()
            all_txs_b = check_db_b.scalars(
                select(CollectionTransaction).where(
                    CollectionTransaction.loan_cycle_id == cycle_id_b
                )
            ).all()
            all_batches_b = check_db_b.scalars(
                select(CollectionBatch).where(
                    CollectionBatch.customer_id == cust_id_b
                )
            ).all()

            status_map_b = {
                s.collection_date: s.status
                for s in check_db_b.scalars(
                    select(DailyAccountStatus).where(
                        DailyAccountStatus.loan_cycle_id == cycle_id_b
                    )
                ).all()
            }

            if out_pay_b[0] == "PAYMENT_OK":
                assert len(corr_records_b) == 0
                assert len(all_txs_b) == 2
                assert len(all_batches_b) == 2
                assert sorted(tx.amount for tx in effective_txs_b) == [
                    Decimal("40000.00"),
                    Decimal("50000.00"),
                ]
                assert total_b == Decimal("90000.00")
                assert status_map_b.get(day_initial_b) == "COLLECTED"
                assert status_map_b.get(day_payment_b) == "COLLECTED"
                assert status_map_b.get(day_corrected_b) is None
            else:
                assert len(corr_records_b) == 1
                assert len(all_txs_b) == 2
                assert len(all_batches_b) == 2
                assert [tx.amount for tx in effective_txs_b] == [
                    Decimal("70000.00")
                ]
                assert (
                    check_db_b.scalar(
                        select(func.count(CollectionBatch.id)).where(
                            CollectionBatch.idempotency_key == pay_key_b
                        )
                    )
                    == 0
                )
                assert (
                    check_db_b.scalar(
                        select(
                            func.count(CustomerSubmissionIdempotency.id)
                        ).where(
                            CustomerSubmissionIdempotency.idempotency_key
                            == pay_key_b
                        )
                    )
                    == 0
                )
                assert total_b == Decimal("70000.00")
                assert status_map_b.get(day_initial_b) is None
                assert status_map_b.get(day_corrected_b) == "COLLECTED"
                assert status_map_b.get(day_payment_b) is None
            print("[PASS] Sub-test B: Competing payment vs correction prevented overpayment and preserved consistency.")
        finally:
            check_db_b.close()

    finally:
        _cleanup_committed_collection_test_records(
            customer_ids=customer_ids,
            account_ids=account_ids,
            cycle_ids=cycle_ids,
            label="Concurrent payment vs correction",
        )


def test_concurrent_payment_versus_leave():
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date, timedelta
    from decimal import Decimal
    from threading import Barrier
    from uuid import uuid4

    from sqlalchemy import func, select

    from app.db.database import SessionLocal
    from app.models.audit_log import AuditLog
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.schemas.collection import (
        CollectionPaymentCreate,
        CustomerCollectionSubmissionCreate,
    )
    from app.services.collection_financial_service import (
        get_effective_total_collected,
    )
    from app.services.collection_service import create_customer_submission
    from app.services.leave_service import (
        mark_account_leave,
        mark_customer_leave,
    )

    print("\n====================================================")
    print(" CONCURRENCY TEST 4: PAYMENT VS LEAVE")
    print("====================================================\n")

    customer_ids = []
    account_ids = []
    cycle_ids = []

    try:
        owner_id, cust_id, acc_id, cycle_id = (
            _create_isolated_concurrency_customer_and_cycle(
                name_prefix="Concurrent PayVsLeave",
                disbursement_days_ago=10,
                principal=Decimal("100000.00"),
                duration_days=100,
                customer_ids=customer_ids,
                account_ids=account_ids,
                cycle_ids=cycle_ids,
            )
        )

        # Part A: Normal payment vs Customer-level Leave
        day_cust = date.today() - timedelta(days=2)
        key_cust = uuid4()
        barrier_cust = Barrier(2)

        def run_payment_cust():
            worker_db = SessionLocal()
            try:
                barrier_cust.wait(timeout=15)
                try:
                    res = create_customer_submission(
                        worker_db,
                        CustomerCollectionSubmissionCreate(
                            customer_id=cust_id,
                            idempotency_key=key_cust,
                            collection_date=day_cust,
                            confirm_leave_override=False,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=cycle_id,
                                    amount=Decimal("2000.00"),
                                    payment_method="CASH",
                                ),
                            ],
                        ),
                        owner_id,
                    )
                    return ("PAYMENT_OK", res)
                except ValueError as exc:
                    return ("PAYMENT_REJECTED", str(exc))
            finally:
                worker_db.close()

        def run_customer_leave():
            worker_db = SessionLocal()
            try:
                barrier_cust.wait(timeout=15)
                return mark_customer_leave(
                    worker_db,
                    customer_id=cust_id,
                    collection_date=day_cust,
                    marked_by=owner_id,
                    reason="Concurrent customer leave",
                )
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f_p = executor.submit(run_payment_cust)
            f_cl = executor.submit(run_customer_leave)
            out_pay_cust = f_p.result(timeout=30)
            out_cust_leave = f_cl.result(timeout=30)

        check_db = SessionLocal()
        try:
            statuses_cust = check_db.scalars(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id,
                    DailyAccountStatus.collection_date == day_cust,
                )
            ).all()
            assert len(statuses_cust) == 1
            st_cust = statuses_cust[0]

            if out_pay_cust[0] == "PAYMENT_OK":
                assert st_cust.status == "COLLECTED"
                assert st_cust.leave_reason is None
                assert out_cust_leave["created_count"] == 0
                assert out_cust_leave["skipped_count"] == 1
                assert (
                    get_effective_total_collected(check_db, cycle_id)
                    == Decimal("2000.00")
                )
                assert (
                    check_db.scalar(
                        select(func.count(CollectionTransaction.id)).where(
                            CollectionTransaction.loan_cycle_id == cycle_id,
                            CollectionTransaction.collection_date == day_cust,
                        )
                    )
                    == 1
                )
                assert (
                    check_db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_id == st_cust.id,
                            AuditLog.action == "COLLECTION_MARKED",
                        )
                    )
                    == 1
                )
                assert (
                    check_db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                            AuditLog.action == "LEAVE_MARKED",
                            AuditLog.new_values["loan_cycle_id"].astext
                            == str(cycle_id),
                            AuditLog.new_values["collection_date"].astext
                            == str(day_cust),
                        )
                    )
                    == 0
                )
            else:
                assert "LEAVE" in out_pay_cust[1]
                assert out_cust_leave["created_count"] == 1
                assert st_cust.status == "LEAVE"
                assert st_cust.leave_reason == "Concurrent customer leave"
                assert (
                    get_effective_total_collected(check_db, cycle_id)
                    == Decimal("0.00")
                )
                assert (
                    check_db.scalar(
                        select(func.count(CollectionBatch.id)).where(
                            CollectionBatch.idempotency_key == key_cust
                        )
                    )
                    == 0
                )
                assert (
                    check_db.scalar(
                        select(func.count(CollectionTransaction.id)).where(
                            CollectionTransaction.loan_cycle_id == cycle_id,
                            CollectionTransaction.collection_date == day_cust,
                        )
                    )
                    == 0
                )
                assert (
                    check_db.scalar(
                        select(func.count(CustomerSubmissionIdempotency.id)).where(
                            CustomerSubmissionIdempotency.idempotency_key
                            == key_cust
                        )
                    )
                    == 0
                )
                assert (
                    check_db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_id == st_cust.id,
                            AuditLog.action == "LEAVE_MARKED",
                        )
                    )
                    == 1
                )
            total_after_part_a = get_effective_total_collected(
                check_db,
                cycle_id,
            )
            print("[PASS] Part A: Normal payment vs customer-level Leave consistent.")
        finally:
            check_db.close()

        # Part B: Normal payment vs Account-level Leave
        day_acc = date.today() - timedelta(days=1)
        key_acc = uuid4()
        barrier_acc = Barrier(2)

        def run_payment_acc():
            worker_db = SessionLocal()
            try:
                barrier_acc.wait(timeout=15)
                try:
                    res = create_customer_submission(
                        worker_db,
                        CustomerCollectionSubmissionCreate(
                            customer_id=cust_id,
                            idempotency_key=key_acc,
                            collection_date=day_acc,
                            confirm_leave_override=False,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=cycle_id,
                                    amount=Decimal("3000.00"),
                                    payment_method="UPI",
                                ),
                            ],
                        ),
                        owner_id,
                    )
                    return ("PAYMENT_OK", res)
                except ValueError as exc:
                    return ("PAYMENT_REJECTED", str(exc))
            finally:
                worker_db.close()

        def run_account_leave():
            worker_db = SessionLocal()
            try:
                barrier_acc.wait(timeout=15)
                return mark_account_leave(
                    worker_db,
                    account_id=acc_id,
                    collection_date=day_acc,
                    marked_by=owner_id,
                    reason="Concurrent account leave",
                )
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            f_pa = executor.submit(run_payment_acc)
            f_al = executor.submit(run_account_leave)
            out_pay_acc = f_pa.result(timeout=30)
            out_acc_leave = f_al.result(timeout=30)

        check_db = SessionLocal()
        try:
            statuses_acc = check_db.scalars(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id,
                    DailyAccountStatus.collection_date == day_acc,
                )
            ).all()
            assert len(statuses_acc) == 1
            st_acc = statuses_acc[0]

            if out_pay_acc[0] == "PAYMENT_OK":
                assert st_acc.status == "COLLECTED"
                assert st_acc.leave_reason is None
                assert out_acc_leave["created_count"] == 0
                assert out_acc_leave["skipped_count"] == 1
                assert (
                    get_effective_total_collected(check_db, cycle_id)
                    == total_after_part_a + Decimal("3000.00")
                )
                assert (
                    check_db.scalar(
                        select(func.count(CollectionTransaction.id)).where(
                            CollectionTransaction.loan_cycle_id == cycle_id,
                            CollectionTransaction.collection_date == day_acc,
                        )
                    )
                    == 1
                )
                assert (
                    check_db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_id == st_acc.id,
                            AuditLog.action == "COLLECTION_MARKED",
                        )
                    )
                    == 1
                )
                assert (
                    check_db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_type == "DAILY_ACCOUNT_STATUS",
                            AuditLog.action == "LEAVE_MARKED",
                            AuditLog.new_values["loan_cycle_id"].astext
                            == str(cycle_id),
                            AuditLog.new_values["collection_date"].astext
                            == str(day_acc),
                        )
                    )
                    == 0
                )
            else:
                assert "LEAVE" in out_pay_acc[1]
                assert out_acc_leave["created_count"] == 1
                assert st_acc.status == "LEAVE"
                assert st_acc.leave_reason == "Concurrent account leave"
                assert (
                    get_effective_total_collected(check_db, cycle_id)
                    == total_after_part_a
                )
                assert (
                    check_db.scalar(
                        select(func.count(CollectionBatch.id)).where(
                            CollectionBatch.idempotency_key == key_acc
                        )
                    )
                    == 0
                )
                assert (
                    check_db.scalar(
                        select(func.count(CollectionTransaction.id)).where(
                            CollectionTransaction.loan_cycle_id == cycle_id,
                            CollectionTransaction.collection_date == day_acc,
                        )
                    )
                    == 0
                )
                assert (
                    check_db.scalar(
                        select(func.count(CustomerSubmissionIdempotency.id)).where(
                            CustomerSubmissionIdempotency.idempotency_key
                            == key_acc
                        )
                    )
                    == 0
                )
                assert (
                    check_db.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_id == st_acc.id,
                            AuditLog.action == "LEAVE_MARKED",
                        )
                    )
                    == 1
                )
            print("[PASS] Part B: Normal payment vs account-level Leave consistent.")
        finally:
            check_db.close()

    finally:
        _cleanup_committed_collection_test_records(
            customer_ids=customer_ids,
            account_ids=account_ids,
            cycle_ids=cycle_ids,
            label="Concurrent payment vs leave",
        )


def test_payment_to_leave_conversion_service():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine
    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_leave_conversion import (
        CollectionTransactionLeaveConversion,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.models.audit_log import AuditLog

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
        CollectionCorrectionCreate,
        PaymentToLeaveCreate,
    )

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account, get_account_details
    from app.services.loan_cycle_service import (
        process_account_closure,
        verify_account_closure,
    )
    from app.services.collection_service import create_collection_batch
    from app.services.leave_service import mark_account_leave
    from app.services.daily_collection_service import (
        get_customer_daily_collection,
    )
    from app.services.collection_financial_service import (
        get_actual_completion_date,
        get_effective_leave_days,
        get_effective_total_collected,
        get_historical_leave_days,
    )
    from app.services.collection_correction_service import (
        convert_payment_to_leave,
        correct_collection_transaction,
    )
    from app.services.collection_history_service import (
        get_account_collection_history,
        get_customer_collection_history,
    )

    print("\n==========================================")
    print(" PAYMENT -> LEAVE SERVICE & FINANCE TESTS")
    print("==========================================\n")

    with engine.connect() as connection:
        outer_transaction = connection.begin()
        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:
            owner = db.scalar(
                select(Owner).where(Owner.is_active.is_(True)).limit(1)
            )
            assert owner is not None

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Payment To Leave Service Customer",
                    mobile_number=(
                        "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )

            today = date.today()
            disburse_date = today - timedelta(days=20)

            # Account 1: 10,000 principal (1,000/day, 10 days) for completion + closure tests
            acc_1 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("10000"),
                        duration_days=10,
                        interest_rate=0,
                        disbursement_date=disburse_date,
                    ),
                ),
                owner.id,
            )
            cycle_1 = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == acc_1.id)
            )
            assert cycle_1 is not None

            # Account 2: 20,000 principal for Leave->Override->Conversion + Multi-payment + Missing status
            acc_2 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("20000"),
                        duration_days=20,
                        interest_rate=0,
                        disbursement_date=disburse_date,
                    ),
                ),
                owner.id,
            )
            cycle_2 = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == acc_2.id)
            )
            assert cycle_2 is not None

            # Account 3: Closed cycle prohibition test
            acc_3 = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("10000"),
                        duration_days=10,
                        interest_rate=0,
                        disbursement_date=disburse_date,
                    ),
                ),
                owner.id,
            )
            cycle_3 = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == acc_3.id)
            )
            assert cycle_3 is not None

            d_10 = today - timedelta(days=10)
            d_9 = today - timedelta(days=9)
            d_8 = today - timedelta(days=8)
            d_7 = today - timedelta(days=7)
            d_6 = today - timedelta(days=6)
            d_5 = today - timedelta(days=5)
            d_4 = today - timedelta(days=4)

            # Prepare acc_1 full repayment across d_10 (5,000) and d_9 (5,000)
            b1 = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_10,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_1.id,
                            amount=Decimal("5000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            b2 = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_9,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_1.id,
                            amount=Decimal("5000.00"),
                            payment_method="UPI",
                        )
                    ],
                ),
                owner.id,
            )
            tx_acc1_d9 = b2.transactions[0]

            # Before conversion: acc_1 is completely repaid and closure-eligible
            assert get_effective_total_collected(db, cycle_1.id) == Decimal("10000.00")
            assert get_actual_completion_date(
                db, cycle_1.id, Decimal("10000.00")
            ) == d_9
            closure_check_before = verify_account_closure(db, acc_1.id)
            assert closure_check_before["eligible_for_closure"] is True

            # 1-5 & Financial 1-7: Convert acc_1 d_9 payment into LEAVE
            conv_result = convert_payment_to_leave(
                db,
                transaction_id=tx_acc1_d9.id,
                conversion_data=PaymentToLeaveCreate(
                    reason="  Customer requested leave after mistake  ",
                    leave_reason="  Shop closed  ",
                ),
                corrected_by=owner.id,
            )
            assert conv_result["original_transaction_id"] == tx_acc1_d9.id
            assert conv_result["status"] == "LEAVE"
            assert conv_result["reason"] == "Customer requested leave after mistake"
            assert conv_result["leave_reason"] == "Shop closed"
            assert conv_result["collection_date"] == d_9
            assert conv_result["account_id"] == acc_1.id
            assert conv_result["loan_cycle_id"] == cycle_1.id
            assert conv_result["corrected_by"] == owner.id

            # Original transaction untouched
            orig_tx_db = db.get(CollectionTransaction, tx_acc1_d9.id)
            assert orig_tx_db is not None
            assert orig_tx_db.amount == Decimal("5000.00")
            assert orig_tx_db.payment_method == "UPI"
            assert orig_tx_db.collection_date == d_9

            # Daily status updated to LEAVE with reason
            acc1_d9_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_1.id,
                    DailyAccountStatus.collection_date == d_9,
                )
            )
            assert acc1_d9_status is not None
            assert acc1_d9_status.status == "LEAVE"
            assert acc1_d9_status.leave_reason == "Shop closed"
            assert acc1_d9_status.id == conv_result["daily_account_status_id"]

            # Conversion relationship persisted
            conv_row = db.get(
                CollectionTransactionLeaveConversion, conv_result["conversion_id"]
            )
            assert conv_row is not None
            assert conv_row.original_transaction_id == tx_acc1_d9.id

            # Financial recalculation checks
            assert get_effective_total_collected(db, cycle_1.id) == Decimal("5000.00")
            assert (
                get_actual_completion_date(db, cycle_1.id, Decimal("10000.00"))
                is None
            )
            assert get_effective_leave_days(db, cycle_1.id) == 1
            assert get_historical_leave_days(db, cycle_1.id) == 1

            acc1_details = get_account_details(db, acc_1.id)
            assert acc1_details is not None
            assert acc1_details.financial_summary.total_collected == Decimal("5000.00")
            assert acc1_details.financial_summary.outstanding_principal == Decimal("5000.00")
            assert acc1_details.financial_summary.total_leave_days == 1
            assert acc1_details.financial_summary.actual_completion_date is None

            daily_ws = get_customer_daily_collection(db, customer.id, d_9)
            ws_acc1 = next(
                row for row in daily_ws["accounts"] if row["account_id"] == acc_1.id
            )
            assert ws_acc1["daily_status"] == "LEAVE"
            assert ws_acc1["leave_reason"] == "Shop closed"
            assert ws_acc1["collected_today"] == Decimal("0.00")
            assert ws_acc1["transactions_today"] == 0
            assert ws_acc1["total_collected"] == Decimal("5000.00")
            assert ws_acc1["outstanding_principal"] == Decimal("5000.00")

            closure_check_after = verify_account_closure(db, acc_1.id)
            assert closure_check_after["eligible_for_closure"] is False
            print("[PASS] Effective payment converted to Leave with full financial & status updates.")

            # Audit logging checks (action lengths <= 30)
            audit_rows = db.scalars(
                select(AuditLog).where(
                    AuditLog.record_id.in_(
                        [acc1_d9_status.id, conv_row.id, tx_acc1_d9.id]
                    )
                )
            ).all()
            actions_seen = {(a.record_type, a.action) for a in audit_rows}
            assert ("DAILY_ACCOUNT_STATUS", "LEAVE_MARKED") in actions_seen
            assert ("COLLECTION_LEAVE_CONVERSION", "CREATED") in actions_seen
            assert ("COLLECTION_TRANSACTION", "CONVERTED_TO_LEAVE") in actions_seen
            assert all(len(a.action) <= 30 for a in audit_rows)
            print("[PASS] Audit logs created cleanly within 30-char action limit.")

            # 6 & 7: Reject already-converted payment & Payment->Payment on converted payment
            conv_count_before = db.scalar(
                select(func.count(CollectionTransactionLeaveConversion.id))
            )
            try:
                convert_payment_to_leave(
                    db,
                    transaction_id=tx_acc1_d9.id,
                    conversion_data=PaymentToLeaveCreate(reason="Duplicate convert"),
                    corrected_by=owner.id,
                )
                assert False, "Duplicate conversion accepted."
            except ValueError as exc:
                assert "already been converted" in str(exc)

            try:
                correct_collection_transaction(
                    db,
                    transaction_id=tx_acc1_d9.id,
                    correction_data=CollectionCorrectionCreate(
                        amount=Decimal("2000.00"),
                        payment_method="CASH",
                        collection_date=d_9,
                        reason="Attempt after leave conversion",
                        confirm_leave_override=True,
                    ),
                    corrected_by=owner.id,
                )
                assert False, "Correction of leave-converted payment accepted."
            except ValueError as exc:
                assert "already been converted" in str(exc)

            # Reject superseded Payment->Payment original
            p_orig_batch = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_8,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            p_orig = p_orig_batch.transactions[0]
            corr_p = correct_collection_transaction(
                db,
                transaction_id=p_orig.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("2000.00"),
                    payment_method="UPI",
                    collection_date=d_7,
                    reason="Corrected to d_7",
                ),
                corrected_by=owner.id,
            )
            try:
                convert_payment_to_leave(
                    db,
                    transaction_id=p_orig.id,
                    conversion_data=PaymentToLeaveCreate(reason="Superseded convert"),
                    corrected_by=owner.id,
                )
                assert False, "Superseded payment conversion accepted."
            except ValueError as exc:
                assert "already been corrected" in str(exc)
            assert (
                db.scalar(select(func.count(CollectionTransactionLeaveConversion.id)))
                == conv_count_before
            )
            print("[PASS] Superseded and already-converted payments rejected without partial writes.")

            # 8: Reject CLOSED LoanCycle
            full_b3 = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_10,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_3.id,
                            amount=Decimal("10000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            tx_closed_cycle = full_b3.transactions[0]
            process_account_closure(
                db,
                account_id=acc_3.id,
                closure_type="COMPLETELY_CLOSED",
                modified_by=owner.id,
                notes="Closed before conversion test",
            )
            try:
                convert_payment_to_leave(
                    db,
                    transaction_id=tx_closed_cycle.id,
                    conversion_data=PaymentToLeaveCreate(reason="Try closed cycle"),
                    corrected_by=owner.id,
                )
                assert False, "Closed LoanCycle conversion accepted."
            except ValueError as exc:
                assert "closed" in str(exc).lower()
            print("[PASS] CLOSED LoanCycle conversion prohibited.")

            # 9: Reject same-date multiple effective payments
            multi_batch_1 = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_6,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_2.id,
                            amount=Decimal("1000.00"),
                            payment_method="UPI",
                        ),
                    ],
                ),
                owner.id,
            )
            multi_tx_1 = multi_batch_1.transactions[0]
            try:
                convert_payment_to_leave(
                    db,
                    transaction_id=multi_tx_1.id,
                    conversion_data=PaymentToLeaveCreate(
                        reason="Try convert one of two payments"
                    ),
                    corrected_by=owner.id,
                )
                assert False, "Same-date multi-payment conversion accepted."
            except ValueError as exc:
                assert "another effective payment exists" in str(exc)

            d6_status = db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_2.id,
                    DailyAccountStatus.collection_date == d_6,
                )
            )
            assert d6_status is not None and d6_status.status == "COLLECTED"
            print("[PASS] Same-date multiple-payment conversion conflict rejected cleanly.")

            # 10: Create DailyAccountStatus when absent and eligible
            absent_batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )
            db.add(absent_batch)
            db.flush()
            absent_status_tx = CollectionTransaction(
                batch_id=absent_batch.id,
                loan_cycle_id=cycle_2.id,
                amount=Decimal("1000.00"),
                payment_method="CASH",
                collection_date=d_5,
                created_by=owner.id,
            )
            db.add(absent_status_tx)
            db.flush()
            conv_absent = convert_payment_to_leave(
                db,
                transaction_id=absent_status_tx.id,
                conversion_data=PaymentToLeaveCreate(
                    reason="Missing status record creation",
                    leave_reason="",
                ),
                corrected_by=owner.id,
            )
            assert conv_absent["leave_reason"] is None
            created_d5_status = db.get(
                DailyAccountStatus, conv_absent["daily_account_status_id"]
            )
            assert created_d5_status is not None and created_d5_status.status == "LEAVE"
            print("[PASS] Absent eligible DailyAccountStatus created as LEAVE.")

            # 11: Reject invalid Leave date (disbursement_date)
            bad_date_batch = CollectionBatch(
                customer_id=customer.id,
                idempotency_key=uuid4(),
                submitted_by=owner.id,
            )
            db.add(bad_date_batch)
            db.flush()
            bad_date_tx = CollectionTransaction(
                batch_id=bad_date_batch.id,
                loan_cycle_id=cycle_2.id,
                amount=Decimal("1000.00"),
                payment_method="CASH",
                collection_date=disburse_date,
                created_by=owner.id,
            )
            db.add(bad_date_tx)
            db.flush()
            try:
                convert_payment_to_leave(
                    db,
                    transaction_id=bad_date_tx.id,
                    conversion_data=PaymentToLeaveCreate(reason="Disbursement date"),
                    corrected_by=owner.id,
                )
                assert False, "Invalid Leave date accepted."
            except ValueError as exc:
                assert "disbursement date" in str(exc)
            print("[PASS] Invalid Leave date rejected.")

            # History Tests (Section 9C): Leave -> Override -> Payment-to-Leave + Metadata
            mark_account_leave(
                db,
                account_id=acc_2.id,
                collection_date=d_4,
                marked_by=owner.id,
                reason="Initial leave on d4",
            )
            override_b = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_4,
                    confirm_leave_override=True,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_2.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            tx_d4 = override_b.transactions[0]
            conv_d4 = convert_payment_to_leave(
                db,
                transaction_id=tx_d4.id,
                conversion_data=PaymentToLeaveCreate(
                    reason="Revert back to leave",
                    leave_reason="Re-marked via conversion",
                ),
                corrected_by=owner.id,
            )

            acc2_hist = get_account_collection_history(db, acc_2.id, limit=100)
            d4_items = [
                item
                for item in acc2_hist["items"]
                if item["collection_date"] == d_4
            ]
            d4_leaves = [
                item for item in d4_items if item["activity_type"] == "LEAVE"
            ]
            d4_payments = [
                item for item in d4_items if item["activity_type"] == "PAYMENT"
            ]
            assert len(d4_leaves) == 2
            assert {item["status"] for item in d4_leaves} == {"CORRECTED", "LEAVE"}
            assert len(d4_payments) == 1
            assert d4_payments[0]["correction_status"] == "SUPERSEDED"
            assert d4_payments[0]["correction_as_original"] is None
            assert d4_payments[0]["leave_conversion"] is not None
            assert (
                d4_payments[0]["leave_conversion"]["conversion_id"]
                == conv_d4["conversion_id"]
            )
            assert (
                d4_payments[0]["leave_conversion"]["leave_reason"]
                == "Re-marked via conversion"
            )
            # Ensure Payment->Payment chain on acc_2 remains unchanged
            p_orig_item = next(
                item
                for item in acc2_hist["items"]
                if item.get("transaction_id") == p_orig.id
            )
            assert p_orig_item["correction_status"] == "SUPERSEDED"
            assert (
                p_orig_item["correction_as_original"]["replacement_transaction_id"]
                == corr_p.replacement_transaction_id
            )
            assert p_orig_item["leave_conversion"] is None

            # Unique activity_ids across customer history
            cust_hist = get_customer_collection_history(db, customer.id, limit=100)
            activity_ids = [item["activity_id"] for item in cust_hist["items"]]
            assert len(activity_ids) == len(set(activity_ids))
            print("[PASS] History conversion metadata, Leave chronology, and uniqueness verified.")

            print("\nALL PAYMENT -> LEAVE SERVICE & FINANCE TESTS PASSED.")
        finally:
            db.close()
            outer_transaction.rollback()
            print("[INFO] Payment -> Leave service test transaction rolled back.")


def test_payment_to_leave_conversion_api():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine, get_db
    from app.main import app
    from app.api.deps import get_current_owner
    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.models.collection_transaction_leave_conversion import (
        CollectionTransactionLeaveConversion,
    )
    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
        CollectionCorrectionCreate,
    )
    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.loan_cycle_service import process_account_closure
    from app.services.collection_service import create_collection_batch
    from app.services.collection_correction_service import (
        correct_collection_transaction,
    )

    print("\n====================================")
    print(" PAYMENT -> LEAVE API TESTS")
    print("====================================\n")

    with engine.connect() as connection:
        outer_transaction = connection.begin()
        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:
            owner = db.scalar(
                select(Owner).where(Owner.is_active.is_(True)).limit(1)
            )
            assert owner is not None

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Payment To Leave API Customer",
                    mobile_number=(
                        "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )

            today = date.today()
            disburse_date = today - timedelta(days=15)

            acc_active = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("20000"),
                        duration_days=20,
                        interest_rate=0,
                        disbursement_date=disburse_date,
                    ),
                ),
                owner.id,
            )
            cycle_active = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == acc_active.id)
            )

            acc_closed = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("10000"),
                        duration_days=10,
                        interest_rate=0,
                        disbursement_date=disburse_date,
                    ),
                ),
                owner.id,
            )
            cycle_closed = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == acc_closed.id)
            )

            d_6 = today - timedelta(days=6)
            d_5 = today - timedelta(days=5)
            d_4 = today - timedelta(days=4)

            # Single payment on d_6 for happy path
            b_single = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_6,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_active.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            tx_single = b_single.transactions[0]

            # Superseded payment on d_5
            b_sup = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_5,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_active.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            tx_sup = b_sup.transactions[0]
            correct_collection_transaction(
                db,
                transaction_id=tx_sup.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("2000.00"),
                    payment_method="UPI",
                    collection_date=today - timedelta(days=3),
                    reason="Moved prior to API test",
                ),
                corrected_by=owner.id,
            )

            # Same-date multiple payments on d_4
            b_multi = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_4,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_active.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        ),
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_active.id,
                            amount=Decimal("1000.00"),
                            payment_method="UPI",
                        ),
                    ],
                ),
                owner.id,
            )
            tx_multi = b_multi.transactions[0]

            # Closed cycle payment
            b_closed = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_6,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_closed.id,
                            amount=Decimal("10000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            tx_closed = b_closed.transactions[0]
            process_account_closure(
                db,
                account_id=acc_closed.id,
                closure_type="COMPLETELY_CLOSED",
                modified_by=owner.id,
            )

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db

            with TestClient(app) as client:
                # 2. Unauthorized rejected (401)
                unauth_resp = client.post(
                    f"/api/collections/transactions/{tx_single.id}/convert-to-leave",
                    json={"reason": "No auth token"},
                )
                assert unauth_resp.status_code == 401
                print("[PASS] Unauthorized Payment -> Leave rejected (401).")

                app.dependency_overrides[get_current_owner] = lambda: owner

                # 1. Successful conversion (201)
                ok_resp = client.post(
                    f"/api/collections/transactions/{tx_single.id}/convert-to-leave",
                    json={
                        "reason": "Wrong entry converted to leave",
                        "leave_reason": "Out of station",
                    },
                )
                assert ok_resp.status_code == 201, ok_resp.text
                body = ok_resp.json()
                assert body["original_transaction_id"] == str(tx_single.id)
                assert body["status"] == "LEAVE"
                assert body["reason"] == "Wrong entry converted to leave"
                assert body["leave_reason"] == "Out of station"
                assert body["account_id"] == str(acc_active.id)
                assert body["loan_cycle_id"] == str(cycle_active.id)
                assert body["collection_date"] == d_6.isoformat()
                assert body["corrected_by"] == str(owner.id)
                print("[PASS] Payment -> Leave API succeeded (201).")

                # History API check
                hist_resp = client.get(
                    f"/api/collections/accounts/{acc_active.id}/history",
                    params={"limit": 50, "offset": 0},
                )
                assert hist_resp.status_code == 200, hist_resp.text
                hist_items = hist_resp.json()["items"]
                converted_pay = next(
                    item
                    for item in hist_items
                    if item.get("transaction_id") == str(tx_single.id)
                )
                assert converted_pay["correction_status"] == "SUPERSEDED"
                assert converted_pay["correction_as_original"] is None
                assert converted_pay["leave_conversion"] is not None
                assert (
                    converted_pay["leave_conversion"]["conversion_id"]
                    == body["conversion_id"]
                )
                print("[PASS] History API returns leave_conversion metadata.")

                conv_count = db.scalar(
                    select(func.count(CollectionTransactionLeaveConversion.id))
                )

                # 3. Unknown transaction (404)
                r_404 = client.post(
                    f"/api/collections/transactions/{uuid4()}/convert-to-leave",
                    json={"reason": "Unknown tx"},
                )
                assert r_404.status_code == 404

                # 4. Closed LoanCycle (409)
                r_closed = client.post(
                    f"/api/collections/transactions/{tx_closed.id}/convert-to-leave",
                    json={"reason": "Closed cycle check"},
                )
                assert r_closed.status_code == 409

                # 5. Superseded & already-converted (409)
                r_sup = client.post(
                    f"/api/collections/transactions/{tx_sup.id}/convert-to-leave",
                    json={"reason": "Superseded check"},
                )
                assert r_sup.status_code == 409

                r_dup = client.post(
                    f"/api/collections/transactions/{tx_single.id}/convert-to-leave",
                    json={"reason": "Duplicate conversion"},
                )
                assert r_dup.status_code == 409

                # 6. Same-date multiple-payment conflict (409)
                r_multi = client.post(
                    f"/api/collections/transactions/{tx_multi.id}/convert-to-leave",
                    json={"reason": "Conflict check"},
                )
                assert r_multi.status_code == 409

                # 7. Invalid input (422)
                r_invalid = client.post(
                    f"/api/collections/transactions/{tx_multi.id}/convert-to-leave",
                    json={"reason": "   "},
                )
                assert r_invalid.status_code == 422

                # 8. No partial DB changes on failed requests
                assert (
                    db.scalar(
                        select(func.count(CollectionTransactionLeaveConversion.id))
                    )
                    == conv_count
                )
                print("[PASS] 404, 409 (closed/superseded/duplicate/multi-payment), 422 & rollback verified.")

            print("\nALL PAYMENT -> LEAVE API TESTS PASSED.")
        finally:
            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(get_current_owner, None)
            db.close()
            outer_transaction.rollback()
            print("[INFO] Payment -> Leave API test transaction rolled back.")


def test_concurrent_payment_to_leave_conversion():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from sqlalchemy import func, select
    from sqlalchemy.exc import IntegrityError

    from app.db.database import SessionLocal
    from app.models.audit_log import AuditLog
    from app.models.collection_transaction_leave_conversion import (
        CollectionTransactionLeaveConversion,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
        PaymentToLeaveCreate,
    )
    from app.services.collection_service import create_collection_batch
    from app.services.collection_correction_service import convert_payment_to_leave
    from app.services.collection_financial_service import (
        get_effective_leave_days,
        get_effective_total_collected,
        get_historical_leave_days,
    )

    print("\n=============================================")
    print(" CONCURRENT PAYMENT -> LEAVE CONVERSION TEST")
    print("=============================================\n")

    customer_ids = []
    account_ids = []
    cycle_ids = []

    try:
        owner_id, cust_id, acc_id, cycle_id = (
            _create_isolated_concurrency_customer_and_cycle(
                name_prefix="ConcPayToLeave",
                disbursement_days_ago=10,
                principal=Decimal("20000"),
                duration_days=20,
                customer_ids=customer_ids,
                account_ids=account_ids,
                cycle_ids=cycle_ids,
            )
        )

        target_date = date.today() - timedelta(days=2)
        setup_db = SessionLocal()
        try:
            batch = create_collection_batch(
                setup_db,
                CollectionBatchCreate(
                    customer_id=cust_id,
                    idempotency_key=uuid4(),
                    collection_date=target_date,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_id,
                            amount=Decimal("2000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner_id,
            )
            tx_id = batch.transactions[0].id
        finally:
            setup_db.close()

        barrier = Barrier(2)

        def _worker(tag: str):
            worker_db = SessionLocal()
            try:
                barrier.wait(timeout=10)
                res = convert_payment_to_leave(
                    worker_db,
                    transaction_id=tx_id,
                    conversion_data=PaymentToLeaveCreate(
                        reason=f"Concurrent attempt {tag}",
                        leave_reason=f"Leave {tag}",
                    ),
                    corrected_by=owner_id,
                )
                return ("ok", res["conversion_id"])
            except (ValueError, IntegrityError) as exc:
                return ("rejected", str(exc))
            finally:
                worker_db.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_worker, "A")
            f2 = pool.submit(_worker, "B")
            outcomes = [f1.result(timeout=20), f2.result(timeout=20)]

        oks = [o for o in outcomes if o[0] == "ok"]
        rejects = [o for o in outcomes if o[0] == "rejected"]
        assert len(oks) == 1, f"Expected 1 winner, got {outcomes}"
        assert len(rejects) == 1, f"Expected 1 rejection, got {outcomes}"

        check_db = SessionLocal()
        try:
            assert (
                check_db.scalar(
                    select(func.count(CollectionTransactionLeaveConversion.id)).where(
                        CollectionTransactionLeaveConversion.original_transaction_id
                        == tx_id
                    )
                )
                == 1
            )
            status_row = check_db.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id,
                    DailyAccountStatus.collection_date == target_date,
                )
            )
            assert status_row is not None and status_row.status == "LEAVE"
            assert get_effective_total_collected(check_db, cycle_id) == Decimal("0.00")
            assert get_effective_leave_days(check_db, cycle_id) == 1
            assert get_historical_leave_days(check_db, cycle_id) == 1
            assert (
                check_db.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.record_id == tx_id,
                        AuditLog.action == "CONVERTED_TO_LEAVE",
                    )
                )
                == 1
            )
            print("[PASS] Concurrent same-payment conversion allowed 1 winner and rolled back loser cleanly.")
        finally:
            check_db.close()

    finally:
        _cleanup_committed_collection_test_records(
            customer_ids=customer_ids,
            account_ids=account_ids,
            cycle_ids=cycle_ids,
            label="Concurrent payment to leave conversion",
        )


def test_payment_to_leave_correction_chain_rules():

    from datetime import date, timedelta
    from decimal import Decimal
    from uuid import uuid4

    from fastapi.testclient import TestClient
    from sqlalchemy import func, select
    from sqlalchemy.orm import Session

    from app.db.database import engine, get_db
    from app.main import app
    from app.api.deps import get_current_owner
    from app.models.owner import Owner
    from app.models.loan_cycle import LoanCycle
    from app.models.audit_log import AuditLog
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_correction import (
        CollectionTransactionCorrection,
    )
    from app.models.collection_transaction_leave_conversion import (
        CollectionTransactionLeaveConversion,
    )
    from app.models.daily_account_status import DailyAccountStatus

    from app.schemas.customer import CustomerCreate
    from app.schemas.account import AccountCreate
    from app.schemas.loan_cycle import LoanCycleCreate
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
        CollectionCorrectionCreate,
        PaymentToLeaveCreate,
    )

    from app.services.customer_service import create_customer
    from app.services.account_service import create_account
    from app.services.collection_service import create_collection_batch
    from app.services.collection_correction_service import (
        convert_payment_to_leave,
        correct_collection_transaction,
    )
    from app.services.collection_financial_service import (
        get_effective_leave_days,
        get_effective_total_collected,
        get_historical_leave_days,
    )

    print("\n====================================================")
    print(" PAYMENT -> LEAVE CORRECTION CHAIN TESTS (T1->T2->T3)")
    print("====================================================\n")

    with engine.connect() as connection:
        outer_transaction = connection.begin()
        db = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        try:
            owner = db.scalar(
                select(Owner).where(Owner.is_active.is_(True)).limit(1)
            )
            assert owner is not None

            customer = create_customer(
                db,
                CustomerCreate(
                    full_name="Chain Payment To Leave Customer",
                    mobile_number=(
                        "9" + str(uuid4().int % 1_000_000_000).zfill(9)
                    ),
                    area="Chennai",
                ),
                owner.id,
            )

            today = date.today()
            disburse_date = today - timedelta(days=15)
            d_6 = today - timedelta(days=6)
            d_5 = today - timedelta(days=5)
            d_4 = today - timedelta(days=4)

            acc = create_account(
                db,
                AccountCreate(
                    customer_id=customer.id,
                    assignment_method="AUTO",
                    initial_loan=LoanCycleCreate(
                        principal_amount=Decimal("20000"),
                        duration_days=20,
                        interest_rate=0,
                        disbursement_date=disburse_date,
                    ),
                ),
                owner.id,
            )
            cycle = db.scalar(
                select(LoanCycle).where(LoanCycle.account_id == acc.id)
            )
            assert cycle is not None

            # Create T1 -> T2 -> T3 chain
            b1 = create_collection_batch(
                db,
                CollectionBatchCreate(
                    customer_id=customer.id,
                    idempotency_key=uuid4(),
                    collection_date=d_6,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle.id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner.id,
            )
            t1 = b1.transactions[0]

            c1 = correct_collection_transaction(
                db,
                transaction_id=t1.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("2000.00"),
                    payment_method="UPI",
                    collection_date=d_5,
                    reason="T1 -> T2",
                ),
                corrected_by=owner.id,
            )
            t2 = db.get(CollectionTransaction, c1.replacement_transaction_id)
            assert t2 is not None

            c2 = correct_collection_transaction(
                db,
                transaction_id=t2.id,
                correction_data=CollectionCorrectionCreate(
                    amount=Decimal("3000.00"),
                    payment_method="CASH",
                    collection_date=d_4,
                    reason="T2 -> T3",
                ),
                corrected_by=owner.id,
            )
            t3 = db.get(CollectionTransaction, c2.replacement_transaction_id)
            assert t3 is not None

            assert get_effective_total_collected(db, cycle.id) == Decimal("3000.00")

            def _snapshot_counts():
                return (
                    db.scalar(
                        select(func.count(CollectionTransactionLeaveConversion.id))
                    ),
                    db.scalar(
                        select(func.count(CollectionTransactionCorrection.id))
                    ),
                    db.scalar(select(func.count(CollectionTransaction.id))),
                    db.scalar(select(func.count(AuditLog.id))),
                    db.scalar(
                        select(func.count(DailyAccountStatus.id)).where(
                            DailyAccountStatus.loan_cycle_id == cycle.id
                        )
                    ),
                )

            snapshot_before = _snapshot_counts()

            def override_get_db():
                yield db

            app.dependency_overrides[get_db] = override_get_db
            app.dependency_overrides[get_current_owner] = lambda: owner

            with TestClient(app) as client:
                # 1. T1 cannot be converted into Leave (service & API)
                try:
                    convert_payment_to_leave(
                        db,
                        transaction_id=t1.id,
                        conversion_data=PaymentToLeaveCreate(reason="Attempt T1"),
                        corrected_by=owner.id,
                    )
                    assert False, "Superseded T1 converted to Leave."
                except ValueError as exc:
                    assert "effective" in str(exc).lower() or "superseded" in str(exc).lower()

                r_t1 = client.post(
                    f"/api/collections/transactions/{t1.id}/convert-to-leave",
                    json={"reason": "Attempt T1 via API"},
                )
                assert r_t1.status_code == 409, r_t1.text
                assert _snapshot_counts() == snapshot_before
                assert get_effective_total_collected(db, cycle.id) == Decimal("3000.00")
                print("[PASS] Superseded T1 rejected (409) with zero partial writes.")

                # 2. T2 cannot be converted into Leave (service & API)
                try:
                    convert_payment_to_leave(
                        db,
                        transaction_id=t2.id,
                        conversion_data=PaymentToLeaveCreate(reason="Attempt T2"),
                        corrected_by=owner.id,
                    )
                    assert False, "Superseded T2 converted to Leave."
                except ValueError as exc:
                    assert "effective" in str(exc).lower() or "superseded" in str(exc).lower()

                r_t2 = client.post(
                    f"/api/collections/transactions/{t2.id}/convert-to-leave",
                    json={"reason": "Attempt T2 via API"},
                )
                assert r_t2.status_code == 409, r_t2.text
                assert _snapshot_counts() == snapshot_before
                assert get_effective_total_collected(db, cycle.id) == Decimal("3000.00")
                print("[PASS] Superseded T2 rejected (409) with zero partial writes.")

                # 3. Effective T3 CAN be converted into Leave
                r_t3 = client.post(
                    f"/api/collections/transactions/{t3.id}/convert-to-leave",
                    json={
                        "reason": "Convert latest effective T3",
                        "leave_reason": "T3 converted to Leave",
                    },
                )
                assert r_t3.status_code == 201, r_t3.text
                t3_body = r_t3.json()
                assert t3_body["original_transaction_id"] == str(t3.id)
                assert t3_body["status"] == "LEAVE"
                assert get_effective_total_collected(db, cycle.id) == Decimal("0.00")
                assert get_effective_leave_days(db, cycle.id) == 1
                assert get_historical_leave_days(db, cycle.id) == 1

                d4_status = db.scalar(
                    select(DailyAccountStatus).where(
                        DailyAccountStatus.loan_cycle_id == cycle.id,
                        DailyAccountStatus.collection_date == d_4,
                    )
                )
                assert d4_status is not None
                assert d4_status.status == "LEAVE"
                assert d4_status.leave_reason == "T3 converted to Leave"
                print("[PASS] Effective T3 converted to Leave (201) and totals/status updated.")

                # 4. T3 converted to Leave cannot be corrected via Payment->Payment
                post_t3_snapshot = _snapshot_counts()
                try:
                    correct_collection_transaction(
                        db,
                        transaction_id=t3.id,
                        correction_data=CollectionCorrectionCreate(
                            amount=Decimal("4000.00"),
                            payment_method="CASH",
                            collection_date=d_4,
                            reason="Attempt Payment->Payment on converted T3",
                            confirm_leave_override=True,
                        ),
                        corrected_by=owner.id,
                    )
                    assert False, "Converted T3 corrected via Payment->Payment."
                except ValueError as exc:
                    assert "already been converted" in str(exc)

                r_corr_t3 = client.post(
                    f"/api/collections/transactions/{t3.id}/correction",
                    json={
                        "amount": "4000.00",
                        "payment_method": "CASH",
                        "collection_date": d_4.isoformat(),
                        "reason": "Attempt API Payment->Payment on converted T3",
                        "confirm_leave_override": True,
                    },
                )
                assert r_corr_t3.status_code == 409, r_corr_t3.text
                assert _snapshot_counts() == post_t3_snapshot
                assert get_effective_total_collected(db, cycle.id) == Decimal("0.00")
                print("[PASS] Converted T3 rejected for subsequent Payment->Payment correction (409).")

            print("\nALL PAYMENT -> LEAVE CORRECTION CHAIN TESTS PASSED.")
        finally:
            app.dependency_overrides.pop(get_db, None)
            app.dependency_overrides.pop(get_current_owner, None)
            db.close()
            outer_transaction.rollback()
            print("[INFO] Correction chain test transaction rolled back.")


def test_concurrent_payment_versus_leave_conversion():

    import time
    from concurrent.futures import ThreadPoolExecutor
    from datetime import date, timedelta
    from decimal import Decimal
    from threading import Barrier, Event
    from uuid import uuid4

    from sqlalchemy import func, select

    from app.db.database import SessionLocal
    from app.models.audit_log import AuditLog
    from app.models.collection_batch import CollectionBatch
    from app.models.collection_transaction import CollectionTransaction
    from app.models.collection_transaction_leave_conversion import (
        CollectionTransactionLeaveConversion,
    )
    from app.models.customer import Customer
    from app.models.customer_submission_idempotency import (
        CustomerSubmissionIdempotency,
    )
    from app.models.daily_account_status import DailyAccountStatus
    from app.schemas.collection import (
        CollectionBatchCreate,
        CollectionPaymentCreate,
        CustomerCollectionSubmissionCreate,
        PaymentToLeaveCreate,
    )
    from app.services.collection_correction_service import convert_payment_to_leave
    from app.services.collection_financial_service import (
        get_effective_leave_days,
        get_effective_total_collected,
        get_historical_leave_days,
    )
    from app.services.collection_service import (
        create_collection_batch,
        create_customer_submission,
    )

    print("\n============================================================")
    print(" CONCURRENCY TEST: NORMAL PAYMENT VS PAYMENT->LEAVE CONVERSION")
    print("============================================================\n")

    customer_ids = []
    account_ids = []
    cycle_ids = []

    try:
        owner_id, cust_id, acc_id, cycle_id = (
            _create_isolated_concurrency_customer_and_cycle(
                name_prefix="PayVsConv",
                disbursement_days_ago=15,
                principal=Decimal("100000.00"),
                duration_days=100,
                customer_ids=customer_ids,
                account_ids=account_ids,
                cycle_ids=cycle_ids,
            )
        )

        day_a = date.today() - timedelta(days=4)
        day_b = date.today() - timedelta(days=3)
        day_c = date.today() - timedelta(days=2)

        setup_db = SessionLocal()
        try:
            tx_a = create_collection_batch(
                setup_db,
                CollectionBatchCreate(
                    customer_id=cust_id,
                    idempotency_key=uuid4(),
                    collection_date=day_a,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner_id,
            ).transactions[0].id

            tx_b = create_collection_batch(
                setup_db,
                CollectionBatchCreate(
                    customer_id=cust_id,
                    idempotency_key=uuid4(),
                    collection_date=day_b,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner_id,
            ).transactions[0].id

            tx_c = create_collection_batch(
                setup_db,
                CollectionBatchCreate(
                    customer_id=cust_id,
                    idempotency_key=uuid4(),
                    collection_date=day_c,
                    payments=[
                        CollectionPaymentCreate(
                            loan_cycle_id=cycle_id,
                            amount=Decimal("1000.00"),
                            payment_method="CASH",
                        )
                    ],
                ),
                owner_id,
            ).transactions[0].id
        finally:
            setup_db.close()

        # ------------------------------------------------------
        # Scenario A: Normal Payment commits first; Conversion waits on lock
        # ------------------------------------------------------
        lock_a = Event()
        pay_key_a = uuid4()

        def _scenario_a_payment():
            db1 = SessionLocal()
            try:
                db1.scalar(
                    select(Customer)
                    .where(Customer.id == cust_id)
                    .with_for_update()
                )
                lock_a.set()
                time.sleep(0.15)
                res = create_customer_submission(
                    db1,
                    CustomerCollectionSubmissionCreate(
                        customer_id=cust_id,
                        idempotency_key=pay_key_a,
                        collection_date=day_a,
                        confirm_leave_override=False,
                        payments=[
                            CollectionPaymentCreate(
                                loan_cycle_id=cycle_id,
                                amount=Decimal("2000.00"),
                                payment_method="UPI",
                            )
                        ],
                    ),
                    owner_id,
                )
                return ("PAYMENT_OK", res["batch_id"])
            finally:
                db1.close()

        def _scenario_a_conversion():
            assert lock_a.wait(timeout=10)
            db2 = SessionLocal()
            try:
                try:
                    res = convert_payment_to_leave(
                        db2,
                        transaction_id=tx_a,
                        conversion_data=PaymentToLeaveCreate(
                            reason="Scenario A conversion race"
                        ),
                        corrected_by=owner_id,
                    )
                    return ("CONV_OK", res["conversion_id"])
                except ValueError as exc:
                    return ("CONV_REJECTED", str(exc))
            finally:
                db2.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            fa_pay = pool.submit(_scenario_a_payment)
            fa_conv = pool.submit(_scenario_a_conversion)
            out_a_pay = fa_pay.result(timeout=20)
            out_a_conv = fa_conv.result(timeout=20)

        assert out_a_pay[0] == "PAYMENT_OK", out_a_pay
        assert out_a_conv[0] == "CONV_REJECTED", out_a_conv
        assert "another effective payment exists" in out_a_conv[1]

        check_db_a = SessionLocal()
        try:
            assert (
                check_db_a.scalar(
                    select(func.count(CollectionTransactionLeaveConversion.id)).where(
                        CollectionTransactionLeaveConversion.original_transaction_id
                        == tx_a
                    )
                )
                == 0
            )
            assert (
                check_db_a.scalar(
                    select(func.count(CollectionTransaction.id)).where(
                        CollectionTransaction.loan_cycle_id == cycle_id,
                        CollectionTransaction.collection_date == day_a,
                    )
                )
                == 2
            )
            st_a = check_db_a.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id,
                    DailyAccountStatus.collection_date == day_a,
                )
            )
            assert st_a is not None and st_a.status == "COLLECTED"
            # Effective total: day_a (1,000 + 2,000) + day_b (1,000) + day_c (1,000) = 5,000
            assert (
                get_effective_total_collected(check_db_a, cycle_id)
                == Decimal("5000.00")
            )
            print("[PASS] Scenario A: Payment committed first; concurrent conversion rejected cleanly.")
        finally:
            check_db_a.close()

        # ------------------------------------------------------
        # Scenario B: Conversion commits first; Unconfirmed Payment waits on lock
        # ------------------------------------------------------
        lock_b = Event()
        pay_key_b = uuid4()

        def _scenario_b_conversion():
            db1 = SessionLocal()
            try:
                db1.scalar(
                    select(Customer)
                    .where(Customer.id == cust_id)
                    .with_for_update()
                )
                lock_b.set()
                time.sleep(0.15)
                res = convert_payment_to_leave(
                    db1,
                    transaction_id=tx_b,
                    conversion_data=PaymentToLeaveCreate(
                        reason="Scenario B conversion race",
                        leave_reason="Leave won lock",
                    ),
                    corrected_by=owner_id,
                )
                return ("CONV_OK", res["conversion_id"])
            finally:
                db1.close()

        def _scenario_b_payment():
            assert lock_b.wait(timeout=10)
            db2 = SessionLocal()
            try:
                try:
                    res = create_customer_submission(
                        db2,
                        CustomerCollectionSubmissionCreate(
                            customer_id=cust_id,
                            idempotency_key=pay_key_b,
                            collection_date=day_b,
                            confirm_leave_override=False,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=cycle_id,
                                    amount=Decimal("2000.00"),
                                    payment_method="CASH",
                                )
                            ],
                        ),
                        owner_id,
                    )
                    return ("PAYMENT_OK", res["batch_id"])
                except ValueError as exc:
                    return ("PAYMENT_REJECTED", str(exc))
            finally:
                db2.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            fb_conv = pool.submit(_scenario_b_conversion)
            fb_pay = pool.submit(_scenario_b_payment)
            out_b_conv = fb_conv.result(timeout=20)
            out_b_pay = fb_pay.result(timeout=20)

        assert out_b_conv[0] == "CONV_OK", out_b_conv
        assert out_b_pay[0] == "PAYMENT_REJECTED", out_b_pay
        assert "LEAVE" in out_b_pay[1]

        check_db_b = SessionLocal()
        try:
            assert (
                check_db_b.scalar(
                    select(func.count(CollectionTransactionLeaveConversion.id)).where(
                        CollectionTransactionLeaveConversion.original_transaction_id
                        == tx_b
                    )
                )
                == 1
            )
            assert (
                check_db_b.scalar(
                    select(func.count(CollectionBatch.id)).where(
                        CollectionBatch.idempotency_key == pay_key_b
                    )
                )
                == 0
            )
            assert (
                check_db_b.scalar(
                    select(func.count(CustomerSubmissionIdempotency.id)).where(
                        CustomerSubmissionIdempotency.idempotency_key == pay_key_b
                    )
                )
                == 0
            )
            assert (
                check_db_b.scalar(
                    select(func.count(CollectionTransaction.id)).where(
                        CollectionTransaction.loan_cycle_id == cycle_id,
                        CollectionTransaction.collection_date == day_b,
                    )
                )
                == 1
            )
            st_b = check_db_b.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id,
                    DailyAccountStatus.collection_date == day_b,
                )
            )
            assert st_b is not None and st_b.status == "LEAVE"
            assert st_b.leave_reason == "Leave won lock"
            # Effective total: day_a (3,000) + day_b (0) + day_c (1,000) = 4,000
            assert (
                get_effective_total_collected(check_db_b, cycle_id)
                == Decimal("4000.00")
            )
            print("[PASS] Scenario B: Conversion committed first; unconfirmed payment rejected cleanly.")
        finally:
            check_db_b.close()

        # ------------------------------------------------------
        # Scenario C: Symmetric Barrier(2) race
        # ------------------------------------------------------
        barrier_c = Barrier(2)
        pay_key_c = uuid4()

        def _scenario_c_payment():
            db1 = SessionLocal()
            try:
                barrier_c.wait(timeout=10)
                try:
                    res = create_customer_submission(
                        db1,
                        CustomerCollectionSubmissionCreate(
                            customer_id=cust_id,
                            idempotency_key=pay_key_c,
                            collection_date=day_c,
                            confirm_leave_override=False,
                            payments=[
                                CollectionPaymentCreate(
                                    loan_cycle_id=cycle_id,
                                    amount=Decimal("2000.00"),
                                    payment_method="CASH",
                                )
                            ],
                        ),
                        owner_id,
                    )
                    return ("PAYMENT_OK", res["batch_id"])
                except ValueError as exc:
                    return ("PAYMENT_REJECTED", str(exc))
            finally:
                db1.close()

        def _scenario_c_conversion():
            db2 = SessionLocal()
            try:
                barrier_c.wait(timeout=10)
                try:
                    res = convert_payment_to_leave(
                        db2,
                        transaction_id=tx_c,
                        conversion_data=PaymentToLeaveCreate(
                            reason="Scenario C symmetric race",
                            leave_reason="Symmetric leave",
                        ),
                        corrected_by=owner_id,
                    )
                    return ("CONV_OK", res["conversion_id"])
                except ValueError as exc:
                    return ("CONV_REJECTED", str(exc))
            finally:
                db2.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            fc_pay = pool.submit(_scenario_c_payment)
            fc_conv = pool.submit(_scenario_c_conversion)
            out_c_pay = fc_pay.result(timeout=20)
            out_c_conv = fc_conv.result(timeout=20)

        assert (out_c_pay[0] == "PAYMENT_OK") != (out_c_conv[0] == "CONV_OK"), (
            f"Expected exclusive serialization on day_c, got pay={out_c_pay}, conv={out_c_conv}"
        )

        check_db_c = SessionLocal()
        try:
            st_c = check_db_c.scalar(
                select(DailyAccountStatus).where(
                    DailyAccountStatus.loan_cycle_id == cycle_id,
                    DailyAccountStatus.collection_date == day_c,
                )
            )
            assert st_c is not None
            if out_c_pay[0] == "PAYMENT_OK":
                assert st_c.status == "COLLECTED"
                assert (
                    get_effective_total_collected(check_db_c, cycle_id)
                    == Decimal("6000.00")
                )
                assert get_effective_leave_days(check_db_c, cycle_id) == 1
                assert get_historical_leave_days(check_db_c, cycle_id) == 1
                assert (
                    check_db_c.scalar(
                        select(func.count(AuditLog.id)).where(
                            AuditLog.record_id == tx_c,
                            AuditLog.action == "CONVERTED_TO_LEAVE",
                        )
                    )
                    == 0
                )
            else:
                assert st_c.status == "LEAVE"
                assert (
                    get_effective_total_collected(check_db_c, cycle_id)
                    == Decimal("3000.00")
                )
                assert get_effective_leave_days(check_db_c, cycle_id) == 2
                assert get_historical_leave_days(check_db_c, cycle_id) == 2
                assert (
                    check_db_c.scalar(
                        select(func.count(CollectionBatch.id)).where(
                            CollectionBatch.idempotency_key == pay_key_c
                        )
                    )
                    == 0
                )
            print("[PASS] Scenario C: Symmetric Barrier race serialized consistently.")
        finally:
            check_db_c.close()

    finally:
        _cleanup_committed_collection_test_records(
            customer_ids=customer_ids,
            account_ids=account_ids,
            cycle_ids=cycle_ids,
            label="Concurrent payment vs conversion",
        )


if __name__ == "__main__":

    test_customer_service()
    test_customer_api()

    test_account_service()
    test_account_api()
    test_account_concurrency()
    test_account_details_service()
    test_account_closure_and_renewal_service()
    test_account_closure_edge_cases()
    test_account_closure_and_renewal_api()
    test_effective_collection_transactions()
    test_collection_service()
    test_collection_api()
    test_leave_service()
    test_leave_api()
    test_daily_collection_read_service()
    test_daily_collection_api()
    test_collection_correction_service()
    test_collection_correction_api()
    test_closed_cycle_collection_correction()
    test_collection_history_service()
    test_collection_history_api()
    test_unified_payment_and_leave_history()
    test_expired_loan_progress()
    test_historical_leave_days_after_override()
    test_actual_repayment_completion()
    test_correction_aware_completion()
    test_customer_collection_submission_service()
    test_customer_collection_submission_api()
    test_customer_submission_idempotency_concurrency()
    test_concurrent_legitimate_same_day_payments()
    test_concurrent_overpayment_prevention()
    test_concurrent_payment_versus_correction()
    test_concurrent_payment_versus_leave()
    test_payment_to_leave_conversion_service()
    test_payment_to_leave_conversion_api()
    test_payment_to_leave_correction_chain_rules()
    test_concurrent_payment_to_leave_conversion()
    test_concurrent_payment_versus_leave_conversion()
    test_complete_financial_summary_and_historical_cycle_metrics()
