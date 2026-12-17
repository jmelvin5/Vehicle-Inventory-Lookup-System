import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    category_id INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE IF NOT EXISTS items (
    item_id       INTEGER PRIMARY KEY,
    name          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    category_id   INTEGER NOT NULL REFERENCES categories(category_id),
    quantity      INTEGER NOT NULL CHECK (quantity >= 0),
    price_cents   INTEGER NOT NULL CHECK (price_cents >= 0),
    reorder_level INTEGER NOT NULL CHECK (reorder_level >= 0)
);

CREATE TABLE IF NOT EXISTS stock_history (
    history_id INTEGER PRIMARY KEY,
    item_id    INTEGER NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    change     INTEGER NOT NULL,
    reason     TEXT    NOT NULL,
    changed_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""

ITEM_SELECT = """
SELECT i.item_id, i.name, c.name AS category, i.quantity,
       i.price_cents, i.reorder_level
FROM items AS i
JOIN categories AS c ON c.category_id = i.category_id
"""


def connect(path="inventory.db"):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def _category_id(conn, name):
    conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
    row = conn.execute(
        "SELECT category_id FROM categories WHERE name = ?", (name,)
    ).fetchone()
    return row["category_id"]


def add_item(conn, name, category, quantity, price_cents, reorder_level):
    with conn:  # commits on success, rolls back on error
        cursor = conn.execute(
            """INSERT INTO items
               (name, category_id, quantity, price_cents, reorder_level)
               VALUES (?, ?, ?, ?, ?)""",
            (name, _category_id(conn, category), quantity,
             price_cents, reorder_level),
        )
        conn.execute(
            "INSERT INTO stock_history (item_id, change, reason) VALUES (?, ?, ?)",
            (cursor.lastrowid, quantity, "Initial stock"),
        )
    return cursor.lastrowid


def get_item(conn, item_id):
    return conn.execute(ITEM_SELECT + " WHERE i.item_id = ?", (item_id,)).fetchone()


def list_items(conn):
    return conn.execute(ITEM_SELECT + " ORDER BY i.name").fetchall()


def search_items(conn, keyword):
    # Escape LIKE wildcards so a search for "%" means a literal percent sign.
    safe = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{safe}%"
    return conn.execute(
        ITEM_SELECT
        + r""" WHERE i.name LIKE ? ESCAPE '\' OR c.name LIKE ? ESCAPE '\'
              ORDER BY i.name""",
        (pattern, pattern),
    ).fetchall()


def update_item(conn, item_id, name, category, price_cents, reorder_level):
    with conn:
        conn.execute(
            """UPDATE items
               SET name = ?, category_id = ?, price_cents = ?, reorder_level = ?
               WHERE item_id = ?""",
            (name, _category_id(conn, category), price_cents,
             reorder_level, item_id),
        )


def adjust_stock(conn, item_id, change, reason):
    with conn:
        cursor = conn.execute(
            """UPDATE items SET quantity = quantity + ?
               WHERE item_id = ? AND quantity + ? >= 0""",
            (change, item_id, change),
        )
        if cursor.rowcount == 0:
            raise ValueError("Item not found, or not enough stock.")
        conn.execute(
            "INSERT INTO stock_history (item_id, change, reason) VALUES (?, ?, ?)",
            (item_id, change, reason),
        )


def delete_item(conn, item_id):
    with conn:
        conn.execute("DELETE FROM items WHERE item_id = ?", (item_id,))


def low_stock(conn):
    return conn.execute(
        ITEM_SELECT
        + " WHERE i.quantity <= i.reorder_level ORDER BY i.quantity, i.name"
    ).fetchall()


def valuation_by_category(conn):
    return conn.execute(
        """SELECT c.name AS category,
                  COUNT(i.item_id) AS item_count,
                  SUM(i.quantity) AS units,
                  SUM(i.quantity * i.price_cents) AS value_cents
           FROM categories AS c
           JOIN items AS i ON i.category_id = c.category_id
           GROUP BY c.category_id
           ORDER BY value_cents DESC"""
    ).fetchall()


def total_value_cents(conn):
    row = conn.execute(
        "SELECT COALESCE(SUM(quantity * price_cents), 0) AS total FROM items"
    ).fetchone()
    return row["total"]


def item_history(conn, item_id):
    return conn.execute(
        """SELECT changed_at, change, reason FROM stock_history
           WHERE item_id = ? ORDER BY history_id""",
        (item_id,),
    ).fetchall()

def items_in_category(conn, category):
    return conn.execute(
        ITEM_SELECT + " Where c.name = ? ORDER BY i.name", (category,)
    ).fetchall()