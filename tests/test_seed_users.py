from unittest.mock import MagicMock

from app.core.security import verify_password
from app.scripts.seed_users import create_seed_user


def test_seed_user_hashes_password_and_sets_requested_role(capsys):
    database = MagicMock()
    database.users.find_one.return_value = None

    created = create_seed_user(
        database,
        full_name="Local Technician",
        email="TECH@example.com",
        department="IT",
        role="TECHNICIAN",
        password="a-strong-local-password",
    )

    assert created is True
    user = database.users.insert_one.call_args.args[0]
    assert user["email"] == "tech@example.com"
    assert user["role"] == "TECHNICIAN"
    assert verify_password("a-strong-local-password", user["hashed_password"])
    assert "a-strong-local-password" not in capsys.readouterr().out


def test_seed_user_does_not_replace_existing_account(capsys):
    database = MagicMock()
    database.users.find_one.return_value = {"_id": object()}

    created = create_seed_user(
        database,
        full_name="Local Admin",
        email="admin@example.com",
        department="IT",
        role="ADMIN",
        password="a-strong-local-password",
    )

    assert created is False
    database.users.insert_one.assert_not_called()
    assert "already exists" in capsys.readouterr().out
