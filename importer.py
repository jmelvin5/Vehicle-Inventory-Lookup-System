import csv
import sqlite3
from decimal import Decimal

import database as db

REQUIRED = ("name", "category", "quantity", "price")


def import_csv(conn, path):
    added, skipped = 0, []
    # utf-8-sig also handles the hidden marker Excel puts at the start of a CSV.
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames or []]
        missing = [c for c in REQUIRED if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"CSV is missing columns: {', '.join(missing)}")

        for line, row in enumerate(reader, start=2):
            try:
                name = row["name"].strip()
                category = row["category"].strip()
                if not name or not category:
                    raise ValueError("blank name or category")
                quantity = int(row["quantity"].strip())
                price = Decimal(row["price"].strip().replace("$", "").replace(",", ""))
                reorder = int((row.get("reorder_level") or "").strip() or 5)
                db.add_item(conn, name, category, quantity,
                            int(round(price * 100)), reorder)
                added += 1
            except sqlite3.IntegrityError:
                skipped.append(f"Line {line}: duplicate name or negative number")
            except (ValueError, ArithmeticError, AttributeError):
                skipped.append(f"Line {line}: missing or invalid value")
    return added, skipped