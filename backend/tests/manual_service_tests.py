import uuid

from sqlalchemy import select,delete,func
from sqlalchemy.orm import Session

from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

from app.db.database import engine, SessionLocal
from app.models.owner import Owner
from app.models.customer import Customer
from app.models.audit_log import AuditLog

from datetime import date,timedelta
from decimal import Decimal

from app.models.loan_cycle import LoanCycle

from app.models.collection_batch import CollectionBatch
from app.models.collection_transaction import CollectionTransaction
from app.models.closure import Closure

from app.schemas.customer import (
    CustomerCreate,
    CustomerUpdate,
    CustomerStatusUpdate,
)

from app.services.customer_service import (
    create_customer,
    get_all_customers,
    get_customer_by_id,
    update_customer,
    update_customer_status,
)

from app.models.account import Account

from app.schemas.account import (
    AccountCreate,
    AccountUpdate,
)

from app.services.account_service import (
    create_account,
    get_all_accounts,
    get_account_by_id,
    get_customer_accounts,
    update_account,
    get_account_details,
)
from app.schemas.loan_cycle import LoanCycleRenewalCreate

from app.services.loan_cycle_service import (
    verify_account_closure,
    process_account_closure,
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

            print("[PASS] Current cycle principal verified.")
            print("[PASS] Daily collection verified.")
            print("[PASS] Total collection calculation verified.")
            print("[PASS] Outstanding principal calculation verified.")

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