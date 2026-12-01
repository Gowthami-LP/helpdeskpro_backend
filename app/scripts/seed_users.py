from datetime import UTC, datetime
from getpass import getpass
from typing import Literal

from pydantic import EmailStr, TypeAdapter
from pymongo.database import Database

from app.core.security import hash_password
from app.database.connection import (
    create_indexes,
    create_mongo_client,
    get_database,
)

SeedRole = Literal["ADMIN", "TECHNICIAN"]
email_validator = TypeAdapter(EmailStr)


def create_seed_user(
    database: Database,
    full_name: str,
    email: str,
    department: str,
    role: SeedRole,
    password: str,
) -> bool:
    """Create an initial development user if it does not exist."""
    if role not in ("ADMIN", "TECHNICIAN"):
        raise ValueError("Seed role must be ADMIN or TECHNICIAN")
    if len(password) < 8:
        raise ValueError("Seed passwords must contain at least 8 characters")
    if not full_name.strip() or not department.strip():
        raise ValueError("Full name and department are required")

    normalized_email = str(email_validator.validate_python(email.strip())).lower()
    existing_user = database.users.find_one({"email": normalized_email})
    if existing_user is not None:
        print(f"{role} account already exists: {normalized_email}")
        return False

    now = datetime.now(UTC)
    user = {
        "full_name": full_name.strip(),
        "email": normalized_email,
        "department": department.strip(),
        "role": role,
        "hashed_password": hash_password(password),
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }
    database.users.insert_one(user)
    print(f"Created {role} account: {normalized_email}")
    return True


def _prompt_for_password(role: str) -> str:
    while True:
        password = getpass(f"Set password for {role} (minimum 8 characters): ")
        confirmation = getpass("Confirm password: ")
        if len(password) < 8:
            print("Password must contain at least 8 characters.")
        elif password != confirmation:
            print("Passwords do not match.")
        else:
            return password


def main() -> None:
    accounts = []
    for role in ("ADMIN", "TECHNICIAN"):
        print(f"\nCreate the local {role} account.")
        accounts.append(
            {
                "full_name": input("Full name: ").strip(),
                "email": input("Email: ").strip(),
                "department": input("Department: ").strip(),
                "role": role,
                "password": _prompt_for_password(role),
            }
        )

    client = create_mongo_client()
    try:
        database = get_database(client)
        create_indexes(database)
        for account in accounts:
            create_seed_user(database, **account)
    finally:
        client.close()


if __name__ == "__main__":
    main()
