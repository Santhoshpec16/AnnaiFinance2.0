from uuid import uuid4
from pydantic import ValidationError

from app.schemas.account import AccountCreate

customer_id = uuid4()

# Test 1: Automatic assignment
auto = AccountCreate(
    customer_id=customer_id,
    assignment_method="AUTO"
)
assert auto.account_number is None

# Test 2: Manual assignment
manual = AccountCreate(
    customer_id=customer_id,
    assignment_method="MANUAL",
    account_number=15
)
assert manual.account_number == 15

# Test 3: Manual without number
try:
    AccountCreate(
        customer_id=customer_id,
        assignment_method="MANUAL"
    )
    raise AssertionError("Expected validation failure")
except ValidationError:
    pass

# Test 4: Automatic with manual number
try:
    AccountCreate(
        customer_id=customer_id,
        assignment_method="AUTO",
        account_number=15
    )
    raise AssertionError("Expected validation failure")
except ValidationError:
    pass

# Test 5: Zero account number
try:
    AccountCreate(
        customer_id=customer_id,
        assignment_method="MANUAL",
        account_number=0
    )
    raise AssertionError("Expected validation failure")
except ValidationError:
    pass

print("All 5 account schema tests passed!")
