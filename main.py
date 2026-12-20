import sqlite3
from decimal import Decimal, InvalidOperation

import database as db
from importer import import_csv
from vehicle_importer import import_vehicles

USD_PER_EUR = Decimal("1.0704")
CURRENCIES = {"USD": ("$", USD_PER_EUR), "EUR": ("€", Decimal(1))}
currency = "USD"

def ask_text(prompt, default=None):
    hint = f" [{default}]" if default is not None else ""
    while True:
        value = input(f"{prompt}{hint}: ").strip()
        if value:
            return value
        if default is not None:
            return default
        print("  This field cannot be blank.")


def ask_int(prompt, default=None, minimum=0):
    while True:
        text = ask_text(prompt, default)
        try:
            number = int(text)
        except ValueError:
            print("  Please enter a whole number.")
            continue
        if minimum is not None and number < minimum:
            print(f"  Must be {minimum} or more.")
            continue
        if abs(number) > 1_000_000:
            print("  That number is too large.")
            continue
        return number


def ask_price(prompt, default_cents=None):
    rate = CURRENCIES[currency][1]
    default = None
    if default_cents is not None:
        default = f"{default_cents * rate / 100:.2f}"
    while True:
        text = ask_text(f"{prompt} ({currency})", default)
        if text == default:
            return default_cents
        try:
            amount = Decimal(text.lstrip("$€"))
            if amount.is_finite() and 0 <= amount <= 1_000_000:
                return int(round(amount * 100 / rate))
        except InvalidOperation:
            pass
        print("  Please enter a price such as 4.99")


def ask_item(conn):
    item = db.get_item(conn, ask_int("Item ID", minimum=1))
    if item is None:
        print("No item with that ID.")
    return item


def money(cents):
    symbol, rate = CURRENCIES[currency]
    return f"{symbol}{cents * rate / 100:,.2f}"


def print_items(items):
    if not items:
        print("No items found.")
        return
    print(f"\n{'ID':<5}{'Name':<26}{'Category':<16}{'Qty':>6}{'Price':>12}  Status")
    print("-" * 72)
    for item in items:
        status = "LOW" if item["quantity"] <= item["reorder_level"] else "OK"
        print(f"{item['item_id']:<5}{item['name'][:25]:<26}"
              f"{item['category'][:15]:<16}{item['quantity']:>6}"
              f"{money(item['price_cents']):>12}  {status}")


# ---------- menu actions ----------

def add(conn):
    name = ask_text("Item name")
    category = ask_text("Category")
    quantity = ask_int("Quantity")
    price = ask_price("Unit price")
    reorder = ask_int("Reorder level (alert at or below)", default="5")
    item_id = db.add_item(conn, name, category, quantity, price, reorder)
    print(f"Added '{name}' with ID {item_id}.")


def view_all(conn):
    print_items(db.list_items(conn))


def search(conn):
    print_items(db.search_items(conn, ask_text("Keyword (name or category)")))


def update(conn):
    item = ask_item(conn)
    if item is None:
        return
    print("Press Enter to keep the current value.")
    name = ask_text("Item name", item["name"])
    category = ask_text("Category", item["category"])
    price = ask_price("Unit price", item["price_cents"])
    reorder = ask_int("Reorder level", default=str(item["reorder_level"]))
    db.update_item(conn, item["item_id"], name, category, price, reorder)
    print("Item updated.")


def adjust(conn):
    item = ask_item(conn)
    if item is None:
        return
    print(f"{item['name']}: {item['quantity']} in stock")
    change = ask_int("Change (+ received, - sold/removed)", minimum=None)
    if change == 0:
        print("No change made.")
        return
    reason = ask_text("Reason", "Delivery" if change > 0 else "Sale")
    db.adjust_stock(conn, item["item_id"], change, reason)
    print(f"New quantity: {item['quantity'] + change}")


def delete(conn):
    item = ask_item(conn)
    if item is None:
        return
    if input(f"Delete '{item['name']}' and its history? (y/n): ").strip().lower() == "y":
        db.delete_item(conn, item["item_id"])
        print("Item deleted.")
    else:
        print("Cancelled.")


def low_stock_report(conn):
    items = db.low_stock(conn)
    if items:
        print(f"\nLOW STOCK ALERT: {len(items)} item(s) need reordering")
        print_items(items)
    else:
        print("All items are above their reorder levels.")


def valuation_report(conn):
    print(f"\n{'Category':<20}{'Items':>7}{'Units':>8}{'Value':>16}")
    print("-" * 51)
    for row in db.valuation_by_category(conn):
        print(f"{row['category'][:19]:<20}{row['item_count']:>7}"
              f"{row['units']:>8}{money(row['value_cents']):>16}")
    print("-" * 51)
    print(f"{'TOTAL INVENTORY VALUE':<35}{money(db.total_value_cents(conn)):>16}")


def history(conn):
    item = ask_item(conn)
    if item is None:
        return
    print(f"\nHistory for {item['name']}")
    for row in db.item_history(conn, item["item_id"]):
        print(f"  {row['changed_at']}  {row['change']:>+6}  {row['reason']}")


def load_csv(conn):
    path = ask_text("CSV file name", "my_data.csv").strip('"')
    try:
        added, skipped = import_csv(conn, path)
    except (OSError, UnicodeDecodeError) as error:
        print(f"Could not read the file: {error}")
        return
    print(f"Imported {added} item(s), skipped {len(skipped)}.")
    for message in skipped:
        print(f"  {message}")


def load_vehicles(conn):
    added, unpriced, missing = import_vehicles(conn)
    print(f"Imported {added} vehicle(s); {unpriced} have no price (shown as 0).")
    for filename in missing:
        print(f"  Not found: {filename}")

def filter_category(conn):
    category = ask_text("Category (Car, Truck, Motorcycle, Used Listing)")
    print_items(db.items_in_category(conn, category))

def switch_currency(conn):
    global currency
    choice = ask_text("Show prices in USD or EUR", currency).upper()
    if choice in CURRENCIES:
        currency = choice
        print(f"Prices are now shown in {currency}.")
    else:
        print("Please type USD or EUR. Nothing changed.")

def lookup_id(conn):
    item = ask_item(conn)
    if item:
        print_items([item])


MENU = {
    "1": ("Add item", add),
    "2": ("View all items", view_all),
    "3": ("Search by keyword", search),
    "4": ("Update item details", update),
    "5": ("Adjust stock", adjust),
    "6": ("Delete item", delete),
    "7": ("Low-stock report", low_stock_report),
    "8": ("Inventory valuation report", valuation_report),
    "9": ("Item stock history", history),
    "10": ("Import items from CSV", load_csv),
    "11": ("Import vehicle JSON files", load_vehicles),
    "12": ("Filter by category", filter_category),
    "13": ("Switch currency (USD/EUR)", switch_currency),
    "14": ("Look up item by ID", lookup_id),
}


def main():
    conn = db.connect()
    try:
        alerts = len(db.low_stock(conn))
        if alerts:
            print(f"\n*** {alerts} item(s) are low on stock. See option 7. ***")

        while True:
            print("\n=== Inventory Lookup & Reporting System ===")
            for key, (label, _) in MENU.items():
                print(f"{key}. {label}")
            print("0. Exit")

            choice = input("Choose an option: ").strip()
            if choice == "0":
                break
            if choice not in MENU:
                print("Invalid choice.")
                continue

            try:
                MENU[choice][1](conn)
            except sqlite3.IntegrityError:
                print("Could not save: an item with that name already exists.")
            except ValueError as error:
                print(error)
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        conn.close()
        print("Goodbye!")


if __name__ == "__main__":
    main()
