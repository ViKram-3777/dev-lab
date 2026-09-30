"""Create a demo user with a realistic pipeline (for screenshots / demos).

Usage:  python scripts/seed_demo.py --username demo        (prompts for a password)
"""
import argparse
import getpass
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from werkzeug.security import generate_password_hash  # noqa: E402

from app import create_app  # noqa: E402
from app.db import get_db  # noqa: E402

# company, role, location, salary, priority, status, days since applied (None = not applied), follow-up offset (days)
SAMPLE = [
    ("Zoho", "Python Developer Intern", "Chennai", "25k/mo", "high", "wishlist", None, None),
    ("Persistent Systems", "Junior Full-Stack Developer", "Pune", "5-6 LPA", "high", "wishlist", None, None),
    ("Postman", "Software Engineer I", "Bengaluru", "12 LPA", "medium", "wishlist", None, None),
    ("Cognizant", "Data Analyst", "Pune", "4.5 LPA", "high", "applied", 6, -1),
    ("Infosys", "Systems Engineer", "Pune", "4 LPA", "medium", "applied", 9, 0),
    ("Capgemini", "Web Developer", "Mumbai", "4.2 LPA", "low", "applied", 3, 4),
    ("Thoughtworks", "Associate Developer", "Pune", "9 LPA", "high", "interview", 18, 2),
    ("Tata Consultancy Services", "Junior Developer", "Nashik", "3.6 LPA", "medium", "offer", 30, None),
    ("StartupX", "Frontend Intern", "Remote", "15k/mo", "low", "rejected", 24, None),
]
PATH = {"wishlist": [], "applied": ["applied"], "interview": ["applied", "interview"],
        "offer": ["applied", "interview", "offer"], "rejected": ["applied", "rejected"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default="demo")
    parser.add_argument("--password", help="Omit to be prompted securely")
    args = parser.parse_args()
    password = args.password or getpass.getpass("Password for demo user: ")

    with create_app().app_context():
        db = get_db()
        if db.execute("SELECT 1 FROM users WHERE username = ?", (args.username,)).fetchone():
            sys.exit(f"User '{args.username}' already exists.")
        user_id = db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                             (args.username, generate_password_hash(password))).lastrowid
        today = date.today()
        positions = {}
        for company, role, location, salary, priority, status, applied_ago, follow in SAMPLE:
            position = positions[status] = positions.get(status, -1) + 1
            applied = (today - timedelta(days=applied_ago)).isoformat() if applied_ago is not None else None
            follow_up = (today + timedelta(days=follow)).isoformat() if follow is not None else None
            app_id = db.execute(
                "INSERT INTO applications (user_id, company, role, location, salary, priority, status, notes, "
                "applied_date, follow_up_date, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, company, role, location, salary, priority, status, "", applied, follow_up, position)).lastrowid
            previous = None
            for step in ["wishlist"] + PATH[status]:
                db.execute("INSERT INTO status_history (application_id, from_status, to_status) VALUES (?, ?, ?)",
                           (app_id, previous, step))
                previous = step
        db.commit()
    print(f"Seeded {len(SAMPLE)} applications for '{args.username}'. Log in at http://127.0.0.1:5000")


if __name__ == "__main__":
    main()
