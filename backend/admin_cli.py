"""Administrator command-line interface for managing AirMes users."""

import argparse
from getpass import getpass

from backend.database import initialize_database
from backend.users import (
    DuplicateUsernameError,
    UserOwnsGroupsError,
    create_user,
    delete_user,
    list_users,
)


def create_argument_parser() -> argparse.ArgumentParser:
    """Create and return the administrator CLI argument parser."""
    parser = argparse.ArgumentParser(description="Manage AirMes users.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create-user", help="Create a user.")
    create_parser.add_argument("username", help="Unique username for the new user.")

    subparsers.add_parser("list-users", help="List existing users.")

    delete_parser = subparsers.add_parser("delete-user", help="Delete a user.")
    delete_parser.add_argument("username", help="Username to delete.")

    return parser


def run_create_user_command(username: str) -> int:
    """Prompt for user details and create one user."""
    display_name = input("Display name: ").strip()
    password = getpass("Password: ")
    password_confirmation = getpass("Confirm password: ")

    if password != password_confirmation:
        print("Error: passwords do not match.")
        return 1

    try:
        user = create_user(username, display_name, password)
    except (DuplicateUsernameError, ValueError) as error:
        print(f"Error: {error}")
        return 1

    print(f"Created user '{user['username']}'.")
    return 0


def run_list_users_command() -> int:
    """Print existing users in a simple table."""
    users = list_users()

    if not users:
        print("No users found.")
        return 0

    print("ID | Username | Display name | Last seen")
    for user in users:
        display_name = user["display_name"] or "-"
        last_seen = user["last_seen"] or "-"
        print(
            f"{user['id']} | {user['username']} | "
            f"{display_name} | {last_seen}"
        )

    return 0


def run_delete_user_command(username: str) -> int:
    """Delete a user and print whether the username was found."""
    try:
        user_was_deleted = delete_user(username)
    except UserOwnsGroupsError as error:
        print(f"Error: {error}")
        return 1

    if user_was_deleted:
        print(f"Deleted user '{username}'.")
    else:
        print(f"User '{username}' was not found.")

    return 0


def main(argument_list: list[str] | None = None) -> int:
    """Initialize the database and run the selected administrator command."""
    parser = create_argument_parser()
    arguments = parser.parse_args(argument_list)
    initialize_database()

    if arguments.command == "create-user":
        return run_create_user_command(arguments.username)
    if arguments.command == "list-users":
        return run_list_users_command()
    if arguments.command == "delete-user":
        return run_delete_user_command(arguments.username)

    parser.error("Unknown command.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
