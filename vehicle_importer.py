import json
from pathlib import Path

import database as db

FILES = {
    "made_up_cars.json": "Car",
    "made_up_trucks.json": "Truck",
    "made_up_motorcycles.json": "Motorcycle",
    "made_up_prices.json": "Used listing",
}


def item_name(record, existing):
    if record.get("variant_name"):
        base = record["variant_name"]
    else:
        parts = (record.get("year"), record.get("brand"), record.get("model"))
        base = " ".join(str(p) for p in parts if p)
    name, number = base, 2
    while name.lower() in existing:
        name, number = f"{base} #{number}", number + 1
    return name


def import_vehicles(conn, folder="."):
    if any(i["category"] in FILES.values() for i in db.list_items(conn)):
        raise ValueError("Vehicle data is already loaded.")

    existing = {i["name"].lower() for i in db.list_items(conn)}
    added, unpriced, missing = 0, 0, []
    for filename, category in FILES.items():
        path = Path(folder) / filename
        if not path.exists():
            missing.append(filename)
            continue
        with open(path, encoding="utf-8") as file:
            records = json.load(file)
        print(f"Loading {len(records)} records from {filename}...")
        for record in records:
            price = record.get("price_eur")
            if price is None:
                unpriced += 1
            name = item_name(record, existing)
            # Files without stock counts default to 1 unit per row.
            db.add_item(conn, name, category, record.get("quantity", 1),
                        round((price or 0) * 100), record.get("reorder_level", 0))
            existing.add(name.lower())
            added += 1
        print(f"  Done: {category}")
    return added, unpriced, missing
