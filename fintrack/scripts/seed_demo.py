"""Create a demo user with six months of realistic sample data (for screenshots / demos).

Usage:  python scripts/seed_demo.py --username demo            (prompts for a password)
"""
import argparse
import getpass
import os
import random
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from app.api import shift_month  # noqa: E402
from app.db import get_db  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default="demo")
    parser.add_argument("--password", help="Omit to be prompted securely")
    args = parser.parse_args()
    password = args.password or getpass.getpass("Password for demo user: ")

    app = create_app()
    rng = random.Random(7)
    with app.app_context():
        db = get_db()
        if db.execute("SELECT 1 FROM users WHERE username = ?", (args.username,)).fetchone():
            sys.exit(f"User '{args.username}' already exists.")
        user_id = db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                             (args.username, generate_password_hash(password))).lastrowid
        this_month = date.today().strftime("%Y-%m")
        for offset in range(-5, 1):
            month = shift_month(this_month, offset)
            rows = [("income", 55000, "Salary", "Monthly salary", 1),
                    ("income", rng.randint(3000, 12000), "Freelance", "Side project", 18),
                    ("expense", 14000, "Rent", "Apartment rent", 3),
                    ("expense", rng.randint(1800, 2600), "Utilities", "Electricity + internet", 7),
                    ("expense", rng.randint(1200, 2500), "Transport", "Metro and fuel", 10),
                    ("expense", rng.randint(900, 4000), "Entertainment", "Movies and OTT", 15),
                    ("expense", rng.randint(2000, 6500), "Shopping", "Clothes and gadgets", 20)]
            rows += [("expense", rng.randint(150, 650), "Food", "Groceries / eating out",
                      rng.randint(1, 27)) for _ in range(12)]
            for tx_type, amount, category, description, day in rows:
                db.execute("INSERT INTO transactions (user_id, type, amount, category, description, date) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           (user_id, tx_type, amount, category, description, f"{month}-{day:02d}"))
        for category, limit in (("Food", 6000), ("Shopping", 5000), ("Entertainment", 2500), ("Transport", 3000)):
            db.execute("INSERT INTO budgets (user_id, category, monthly_limit) VALUES (?, ?, ?)",
                       (user_id, category, limit))
        db.commit()
    print(f"Seeded demo data for '{args.username}'. Log in at http://127.0.0.1:5000")


if __name__ == "__main__":
    main()
