"""SQLite-backed store, search, flag detection, and simulated-send logic for Part C."""

import csv
import datetime as dt
import json
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ORDERS_CSV = os.path.join(BASE_DIR, "orders.csv")
DEFAULT_TICKETS_CSV = os.path.join(BASE_DIR, "tickets.csv")
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "support.db")
DEFAULT_OUTBOX_PATH = os.path.join(BASE_DIR, "simulated_sends.jsonl")

STALE_SHIPPED_DAYS = 7.0


def parse_ref_date(ref_date=None):
    """Parse an ISO date/datetime string or return current local time."""
    if ref_date is None:
        return dt.datetime.now().replace(microsecond=0)
    if isinstance(ref_date, dt.datetime):
        return ref_date
    return dt.datetime.fromisoformat(ref_date.strip())


def _file_stamp(path):
    st = os.stat(path)
    return f"{st.st_mtime_ns}:{st.st_size}"


def init_schema(conn):
    """Create tables and indexes for fast lookup at 1 lakh+ orders."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            customer_phone TEXT NOT NULL,
            customer_name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL,
            courier TEXT NOT NULL,
            awb TEXT NOT NULL,
            pincode TEXT NOT NULL,
            items TEXT NOT NULL,
            total INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_orders_phone_created
            ON orders(customer_phone, created_at DESC, order_id DESC);
        CREATE INDEX IF NOT EXISTS idx_orders_awb
            ON orders(awb);
        CREATE INDEX IF NOT EXISTS idx_orders_status_created
            ON orders(status, created_at);

        CREATE TABLE IF NOT EXISTS tickets (
            ticket_id TEXT PRIMARY KEY,
            customer_phone TEXT NOT NULL,
            created_at TEXT NOT NULL,
            channel TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_tickets_status_phone
            ON tickets(status, customer_phone, created_at DESC);

        CREATE TABLE IF NOT EXISTS simulated_sends (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sent_at TEXT NOT NULL,
            ticket_id TEXT NOT NULL,
            customer_phone TEXT NOT NULL,
            order_id TEXT NOT NULL,
            order_status TEXT NOT NULL,
            channel TEXT NOT NULL,
            reply_text TEXT NOT NULL,
            mode TEXT NOT NULL
        );
        """
    )


def connect_and_sync(
    db_path=DEFAULT_DB_PATH,
    orders_csv=DEFAULT_ORDERS_CSV,
    tickets_csv=DEFAULT_TICKETS_CSV,
    force_reload=False,
):
    """Open SQLite connection and sync from CSVs if missing or modified."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    init_schema(conn)

    stamp_orders = _file_stamp(orders_csv)
    stamp_tickets = _file_stamp(tickets_csv)

    cur = conn.execute("SELECT key, value FROM meta")
    meta = {row["key"]: row["value"] for row in cur.fetchall()}

    sync_version = "2"

    needs_sync = (
        force_reload
        or meta.get("sync_version") != sync_version
        or meta.get("orders_stamp") != stamp_orders
        or meta.get("tickets_stamp") != stamp_tickets
    )
    if needs_sync:
        with conn:
            conn.execute("DELETE FROM orders")
            conn.execute("DELETE FROM tickets")

            with open(orders_csv, encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                order_rows = [
                    (
                        r["order_id"].strip().upper(),
                        r["customer_phone"].strip(),
                        r["customer_name"].strip(),
                        r["created_at"].strip(),
                        r["status"].strip().lower(),
                        r["courier"].strip(),
                        r["awb"].strip().upper(),
                        r["pincode"].strip(),
                        r["items"].strip(),
                        int(r["total"].strip()),
                    )
                    for r in reader
                ]
            conn.executemany(
                """
                INSERT INTO orders (
                    order_id, customer_phone, customer_name, created_at,
                    status, courier, awb, pincode, items, total
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                order_rows,
            )

            with open(tickets_csv, encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                ticket_rows = [
                    (
                        r["ticket_id"].strip().upper(),
                        r["customer_phone"].strip(),
                        r["created_at"].strip(),
                        r["channel"].strip().lower(),
                        r["message"].strip(),
                        r["status"].strip().lower(),
                    )
                    for r in reader
                ]
            conn.executemany(
                """
                INSERT INTO tickets (
                    ticket_id, customer_phone, created_at, channel, message, status
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                ticket_rows,
            )

            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('sync_version', ?)",
                (sync_version,),
            )

            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('orders_stamp', ?)",
                (stamp_orders,),
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('tickets_stamp', ?)",
                (stamp_tickets,),
            )

    return conn


def order_age_days(created_at_str, ref_dt):
    """Compute age in days from created_at (proxy for shipped_at when shipped)."""
    created_dt = dt.datetime.fromisoformat(created_at_str)
    return (ref_dt - created_dt).total_seconds() / 86400.0


def is_stale_shipped(order_row, ref_dt):
    """Return True if order is shipped and older than 7 days via created_at proxy."""
    if order_row["status"] != "shipped":
        return False
    return order_age_days(order_row["created_at"], ref_dt) > STALE_SHIPPED_DAYS


def get_multi_ticket_customers(conn):
    """Return customers with strictly more than 1 open ticket."""
    rows = conn.execute(
        """
        SELECT customer_phone,
               COUNT(*) AS open_count,
               GROUP_CONCAT(ticket_id, ', ') AS ticket_ids
        FROM tickets
        WHERE status = 'open'
        GROUP BY customer_phone
        HAVING COUNT(*) > 1
        ORDER BY open_count DESC, customer_phone ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_stale_shipped_orders(conn, ref_date=None):
    """Return shipped orders older than 7 days using created_at as ship-date proxy."""
    ref_dt = parse_ref_date(ref_date)
    rows = conn.execute(
        """
        SELECT *
        FROM orders
        WHERE status = 'shipped'
        ORDER BY created_at ASC, order_id ASC
        """
    ).fetchall()
    flagged = []
    for r in rows:
        age = order_age_days(r["created_at"], ref_dt)
        if age > STALE_SHIPPED_DAYS:
            item = dict(r)
            item["age_days_proxy"] = round(age, 2)
            flagged.append(item)
    return flagged


SEARCH_CUSTOMERS_SQL = """
    SELECT DISTINCT customer_phone
    FROM orders
    WHERE customer_phone = ?
       OR order_id = ?
       OR awb = ?
    ORDER BY customer_phone ASC
"""

CUSTOMER_ORDERS_SQL = """
    SELECT *
    FROM orders
    WHERE customer_phone = ?
    ORDER BY created_at DESC, order_id DESC
"""


def search_customer_orders(conn, query, ref_date=None):
    """Look up phone, order ID, or AWB using indexed equality and return orders newest first."""
    q = query.strip()
    if not q:
        return {"query": query, "customers": []}

    q_upper = q.upper()
    ref_dt = parse_ref_date(ref_date)
    matched_rows = conn.execute(SEARCH_CUSTOMERS_SQL, (q, q_upper, q_upper)).fetchall()

    multi_map = {r["customer_phone"]: r["open_count"] for r in get_multi_ticket_customers(conn)}
    customers = []
    for m in matched_rows:
        phone = m["customer_phone"]
        orders = conn.execute(CUSTOMER_ORDERS_SQL, (phone,)).fetchall()

        open_tickets = conn.execute(
            """
            SELECT *
            FROM tickets
            WHERE customer_phone = ? AND status = 'open'
            ORDER BY created_at DESC, ticket_id DESC
            """,
            (phone,),
        ).fetchall()

        enriched_orders = []
        for o in orders:
            od = dict(o)
            age = order_age_days(od["created_at"], ref_dt)
            od["age_days_proxy"] = round(age, 2)
            od["flag_stale_shipped"] = od["status"] == "shipped" and age > STALE_SHIPPED_DAYS
            od["direct_match"] = (
                od["customer_phone"] == q
                or od["order_id"] == q_upper
                or (od["awb"] != "" and od["awb"] == q_upper)
            )
            enriched_orders.append(od)

        customers.append(
            {
                "customer_phone": phone,
                "customer_name": enriched_orders[0]["customer_name"] if enriched_orders else "",
                "open_ticket_count": len(open_tickets),
                "flag_multi_open_tickets": phone in multi_map,
                "orders": enriched_orders,
                "open_tickets": [dict(t) for t in open_tickets],
            }
        )

    return {"query": q, "customers": customers}


def suggest_reply(order_row, customer_name="", ref_date=None):
    """Build a status-based suggested reply for packed/shipped/delivered/returned."""
    greeting_name = customer_name or (order_row["customer_name"] if order_row else "there")
    if not order_row:
        return (
            f"Hi {greeting_name}, thanks for reaching out to Daily Brew. "
            "Could you please share your order ID so we can check your shipment status right away?"
        )

    oid = order_row["order_id"]
    items = order_row["items"]
    status = order_row["status"]
    courier = order_row["courier"] or "our courier partner"
    awb = order_row["awb"] or "pending"
    ref_dt = parse_ref_date(ref_date)

    if status == "packed":
        return (
            f"Hi {greeting_name}, your order {oid} ({items}) is packed and awaiting "
            "courier pickup. Orders usually ship within 1-2 business days, and "
            "tracking details will be shared as soon as it dispatches."
        )

    if status == "shipped":
        stale = is_stale_shipped(order_row, ref_dt)
        extra = (
            f" Since it has been over 7 days since order creation, we are escalating "
            f"this with {courier} for an urgent status update."
            if stale
            else " Delivery typically takes 3-7 business days depending on pin code."
        )
        return (
            f"Hi {greeting_name}, your order {oid} ({items}) was shipped via {courier} "
            f"(AWB: {awb}).{extra}"
        )

    if status == "delivered":
        return (
            f"Hi {greeting_name}, our tracking for order {oid} ({items}) via {courier} "
            f"(AWB: {awb}) shows as delivered. Could you please check with household "
            "members or building reception? If you still haven't received it, reply here "
            "so we can raise a delivery check with the courier."
        )

    if status == "returned":
        return (
            f"Hi {greeting_name}, your order {oid} ({items}) via {courier} (AWB: {awb}) "
            "was marked as returned to origin (RTO). Please confirm whether you would "
            "prefer a reshipment (and verify your address) or a refund (processed in 5-7 business days for prepaid orders)."
        )

    return (
        f"Hi {greeting_name}, we are checking on your order {oid} ({status}) and "
        "will update you shortly."
    )


def get_open_tickets_view(conn, ref_date=None):
    """Return open tickets paired with customer's latest order, flags, and suggested reply."""
    ref_dt = parse_ref_date(ref_date)
    multi_map = {r["customer_phone"]: r["open_count"] for r in get_multi_ticket_customers(conn)}

    tickets = conn.execute(
        """
        SELECT *
        FROM tickets
        WHERE status = 'open'
        ORDER BY created_at DESC, ticket_id DESC
        """
    ).fetchall()

    results = []
    for t in tickets:
        td = dict(t)
        latest = conn.execute(
            """
            SELECT *
            FROM orders
            WHERE customer_phone = ?
            ORDER BY created_at DESC, order_id DESC
            LIMIT 1
            """,
            (td["customer_phone"],),
        ).fetchone()
        latest_dict = dict(latest) if latest else None

        stale_flag = bool(latest_dict and is_stale_shipped(latest_dict, ref_dt))
        multi_flag = td["customer_phone"] in multi_map
        if latest_dict:
            latest_dict["age_days_proxy"] = round(order_age_days(latest_dict["created_at"], ref_dt), 2)
            latest_dict["flag_stale_shipped"] = stale_flag

        results.append(
            {
                "ticket": td,
                "latest_order": latest_dict,
                "flag_multi_open_tickets": multi_flag,
                "open_ticket_count": multi_map.get(td["customer_phone"], 1),
                "flag_stale_shipped": stale_flag,
                "suggested_reply": suggest_reply(latest_dict, ref_date=ref_dt),
            }
        )
    return results


def get_ticket_detail(conn, ticket_id, ref_date=None):
    """Return a single ticket paired with customer's latest order and suggested reply."""
    ref_dt = parse_ref_date(ref_date)
    ticket = conn.execute(
        "SELECT * FROM tickets WHERE ticket_id = ?",
        (ticket_id.strip().upper(),),
    ).fetchone()
    if not ticket:
        return None
    td = dict(ticket)
    latest = conn.execute(
        """
        SELECT *
        FROM orders
        WHERE customer_phone = ?
        ORDER BY created_at DESC, order_id DESC
        LIMIT 1
        """,
        (td["customer_phone"],),
    ).fetchone()
    latest_dict = dict(latest) if latest else None
    return {
        "ticket": td,
        "latest_order": latest_dict,
        "suggested_reply": suggest_reply(latest_dict, ref_date=ref_dt),
    }


def save_simulated_send(
    conn,
    ticket,
    latest_order,
    reply_text,
    outbox_path=DEFAULT_OUTBOX_PATH,
    sent_at=None,
):
    """Persist a simulated reply locally in SQLite and JSONL (never sends externally)."""
    timestamp = sent_at or dt.datetime.now().replace(microsecond=0).isoformat()
    order_id = latest_order["order_id"] if latest_order else ""
    order_status = latest_order["status"] if latest_order else "unknown"
    mode = "SIMULATED_LOCAL_ONLY"

    with conn:
        conn.execute(
            """
            INSERT INTO simulated_sends (
                sent_at, ticket_id, customer_phone, order_id, order_status,
                channel, reply_text, mode
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                timestamp,
                ticket["ticket_id"],
                ticket["customer_phone"],
                order_id,
                order_status,
                ticket["channel"],
                reply_text,
                mode,
            ),
        )

    record = {
        "sent_at": timestamp,
        "ticket_id": ticket["ticket_id"],
        "customer_phone": ticket["customer_phone"],
        "order_id": order_id,
        "order_status": order_status,
        "channel": ticket["channel"],
        "reply_text": reply_text,
        "mode": mode,
        "external_delivery": False,
    }
    if outbox_path:
        with open(outbox_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def list_simulated_sends(conn, limit=20):
    """Return recent locally saved simulated sends."""
    rows = conn.execute(
        """
        SELECT *
        FROM simulated_sends
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]
