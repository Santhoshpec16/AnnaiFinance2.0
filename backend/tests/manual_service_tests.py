import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.database import engine, SessionLocal
from app.models.owner import Owner
from app.models.customer import Customer
from app.models.audit_log import AuditLog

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


if __name__ == "__main__":

    test_customer_service()
    test_customer_api()
