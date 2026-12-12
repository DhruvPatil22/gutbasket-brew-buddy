"""Deterministic generator for Part C sample data (orders.csv and tickets.csv).

Preserves the 4 original starter order rows (DB10231-DB10234) and 2 original
starter ticket rows (T501-T502) verbatim, adds targeted fixture rows so every
status (packed, shipped, delivered, returned), both operational flags, and
newest-first multi-order sorting are demonstrable, and grows orders.csv to
1,000 rows repeatably without duplicating rows on re-runs.
"""

import csv
import datetime as dt
import os
import random

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ORDERS_CSV = os.path.join(BASE_DIR, "orders.csv")
TICKETS_CSV = os.path.join(BASE_DIR, "tickets.csv")

ORDER_HEADERS = [
    "order_id",
    "customer_phone",
    "customer_name",
    "created_at",
    "status",
    "courier",
    "awb",
    "pincode",
    "items",
    "total",
]

TICKET_HEADERS = [
    "ticket_id",
    "customer_phone",
    "created_at",
    "channel",
    "message",
    "status",
]

# Exact starter rows from the assignment specification (preserved verbatim).
STARTER_ORDER_LINES = [
    'DB10231,9876500011,Asha R,2026-11-20T10:12:00,shipped,Delhivery,DL883201,560034,"Cold Brew 6-pack x1",540',
    'DB10232,9876500022,Rohit K,2026-11-21T14:40:00,delivered,BlueDart,BD772110,400050,"Beans 250g x2",798',
    'DB10233,9876500011,Asha R,2026-11-25T09:05:00,packed,,,560034,"Instant Coffee x3",747',
    'DB10234,9876500033,Meera S,2026-11-18T18:22:00,returned,Delhivery,DL883355,110017,"Cold Brew 6-pack x1",540',
]

STARTER_TICKET_LINES = [
    'T501,9876500011,2026-11-26T11:00:00,whatsapp,"where is my order??",open',
    'T502,9876500033,2026-11-26T12:30:00,email,"I never got my coffee, refund please",open',
]

STARTER_ORDER_IDS = {"DB10231", "DB10232", "DB10233", "DB10234"}
STARTER_TICKET_IDS = {"T501", "T502"}

# Deterministic fixtures ensuring every status, newest-first multi-order
# history, >7d shipped flag, <=7d shipped non-flag, and >1 open ticket flag
# are all visible in open tickets and searches (e.g. with ref-date 2026-11-29).
FIXTURE_ORDERS = [
    # Vikram N (9876500044): older delivered order + newer shipped (>7d as of Nov 29)
    ("DB20001", "9876500044", "Vikram N", "2026-11-10T08:30:00", "delivered", "Delhivery", "DL900001", "560001", "Beans 250g x1", "399"),
    ("DB20002", "9876500044", "Vikram N", "2026-11-17T09:15:00", "shipped", "BlueDart", "BD900002", "560001", "Cold Brew 6-pack x2", "1000"),
    # Priya M (9876500055): recent shipped order (<=7d as of Nov 29) + 2 open tickets
    ("DB20003", "9876500055", "Priya M", "2026-11-27T13:20:00", "shipped", "Delhivery", "DL900003", "400001", "Instant Coffee x2", "498"),
    # Kabir D (9876500066): packed order with older returned order
    ("DB20004", "9876500066", "Kabir D", "2026-11-05T16:45:00", "returned", "BlueDart", "BD900004", "110001", "Cold Brew 6-pack x1", "540"),
    ("DB20005", "9876500066", "Kabir D", "2026-11-28T11:10:00", "packed", "", "", "110001", "Beans 250g x1", "399"),
]

FIXTURE_TICKETS = [
    # Rohit K (delivered latest order DB10232)
    ("T503", "9876500022", "2026-11-26T14:00:00", "whatsapp", "App says delivered but I didn't receive it", "open"),
    # Vikram N (2 open tickets -> triggers >1 open ticket flag; latest order DB20002 shipped >7d)
    ("T504", "9876500044", "2026-11-25T10:00:00", "email", "Order DB20002 stuck in transit for over a week", "open"),
    ("T505", "9876500044", "2026-11-27T09:30:00", "whatsapp", "Still waiting on tracking update for DB20002", "open"),
    # Priya M (2 open tickets -> triggers >1 open ticket flag; latest order DB20003 shipped <=7d on Nov 29)
    ("T506", "9876500055", "2026-11-28T15:00:00", "whatsapp", "When will my instant coffee arrive?", "open"),
    ("T507", "9876500055", "2026-11-28T18:20:00", "chat", "Can you share AWB for my order?", "open"),
    # Kabir D (closed ticket + open ticket on packed order)
    ("T508", "9876500066", "2026-11-12T10:00:00", "email", "Refund for returned DB20004", "closed"),
    ("T509", "9876500066", "2026-11-29T09:00:00", "whatsapp", "Has my new beans order shipped yet?", "open"),
]

CATALOG = [
    ("Cold Brew 6-pack x1", 540),
    ("Cold Brew 6-pack x2", 1000),
    ("Beans 250g x1", 399),
    ("Beans 250g x2", 798),
    ("Instant Coffee x1", 249),
    ("Instant Coffee x2", 498),
    ("Instant Coffee x3", 747),
    ("Cold Brew 6-pack x1, Instant Coffee x1", 789),
]

FIRST_NAMES = [
    "Aarav", "Aditi", "Ananya", "Arjun", "Dev", "Diya", "Isha", "Karan",
    "Kavya", "Manish", "Neha", "Nikhil", "Pooja", "Pranav", "Rahul", "Riya",
    "Rohan", "Sanya", "Siddharth", "Sneha", "Tanvi", "Varun", "Yash", "Zoya",
]
LAST_INITIALS = ["A", "B", "D", "G", "K", "M", "N", "P", "R", "S", "T", "V"]
PINCODES = ["560034", "560001", "400050", "400001", "110017", "110001", "500081", "600001", "411001", "700001"]
COURIERS = [("Delhivery", "DL"), ("BlueDart", "BD")]
STATUS_WEIGHTS = ["delivered"] * 52 + ["shipped"] * 24 + ["packed"] * 16 + ["returned"] * 8
CHANNELS = ["whatsapp", "email", "chat"]


def _read_preserved_starter_lines(path, id_set, fallback_lines):
    """Read existing starter lines verbatim if present, preserving exact text."""
    if not os.path.exists(path):
        return list(fallback_lines)

    preserved = {}
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line.rstrip("\r\n") for line in f if line.strip()]

    for line in lines[1:]:
        row_id = line.split(",", 1)[0].strip()
        if row_id in id_set and row_id not in preserved:
            preserved[row_id] = line

    result = []
    for fallback in fallback_lines:
        row_id = fallback.split(",", 1)[0].strip()
        result.append(preserved.get(row_id, fallback))
    return result


def _format_csv_row(fields):
    """Format a row cleanly with standard CSV quoting."""
    from io import StringIO

    buf = StringIO()
    writer = csv.writer(buf, lineterminator="")
    writer.writerow(fields)
    return buf.getvalue()


def generate(total_orders=1000, total_tickets=30, seed=42):
    """Generate orders.csv and tickets.csv deterministically and repeatably."""
    rng = random.Random(seed)

    starter_orders = _read_preserved_starter_lines(ORDERS_CSV, STARTER_ORDER_IDS, STARTER_ORDER_LINES)
    starter_tickets = _read_preserved_starter_lines(TICKETS_CSV, STARTER_TICKET_IDS, STARTER_TICKET_LINES)

    order_lines = list(starter_orders)
    for row in FIXTURE_ORDERS:
        order_lines.append(_format_csv_row(row))

    # Build a pool of synthetic customers so many customers have multiple orders.
    customers = []
    for idx in range(380):
        phone = f"98765{10000 + idx:05d}"
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_INITIALS)}"
        pincode = rng.choice(PINCODES)
        customers.append((phone, name, pincode))

    base_dt = dt.datetime(2026, 11, 1, 8, 0, 0)
    next_order_num = 20006
    awb_counter = 910000

    generated_orders_meta = []
    while len(order_lines) < total_orders:
        phone, name, pincode = rng.choice(customers)
        order_id = f"DB{next_order_num}"
        next_order_num += 1

        # Spread timestamps between Nov 1 and Nov 29, 2026.
        offset_minutes = rng.randint(0, 28 * 24 * 60 + 10 * 60)
        created_dt = base_dt + dt.timedelta(minutes=offset_minutes)
        created_at = created_dt.strftime("%Y-%m-%dT%H:%M:%S")

        status = rng.choice(STATUS_WEIGHTS)
        if status == "packed":
            courier = ""
            awb = ""
        else:
            courier, prefix = rng.choice(COURIERS)
            awb_counter += 1
            awb = f"{prefix}{awb_counter}"

        items, total = rng.choice(CATALOG)
        row = (order_id, phone, name, created_at, status, courier, awb, pincode, items, str(total))
        order_lines.append(_format_csv_row(row))
        generated_orders_meta.append((order_id, phone, created_dt, status))

    ticket_lines = list(starter_tickets)
    for row in FIXTURE_TICKETS:
        ticket_lines.append(_format_csv_row(row))

    sample_messages = {
        "packed": [
            "Order placed two days ago, when will it ship?",
            "Status still shows packed, any update?",
        ],
        "shipped": [
            "Where is my shipment? Tracking hasn't moved",
            "Please share delivery ETA for my order",
        ],
        "delivered": [
            "Marked delivered but package is missing",
            "Received parcel, had a question about invoice",
        ],
        "returned": [
            "Why was my order returned to seller?",
            "Need refund or reship for returned order",
        ],
    }

    next_ticket_num = 510
    # Add remaining tickets deterministically across generated orders.
    while len(ticket_lines) < total_tickets and generated_orders_meta:
        order_id, phone, order_dt, order_status = rng.choice(generated_orders_meta)
        ticket_dt = min(order_dt + dt.timedelta(hours=rng.randint(12, 120)), dt.datetime(2026, 11, 29, 11, 0, 0))
        ticket_id = f"T{next_ticket_num}"
        next_ticket_num += 1
        channel = rng.choice(CHANNELS)
        message = rng.choice(sample_messages[order_status]) + f" ({order_id})"
        ticket_status = "closed" if rng.random() < 0.35 else "open"
        ticket_lines.append(
            _format_csv_row(
                (ticket_id, phone, ticket_dt.strftime("%Y-%m-%dT%H:%M:%S"), channel, message, ticket_status)
            )
        )

    with open(ORDERS_CSV, "w", encoding="utf-8", newline="") as f:
        f.write(",".join(ORDER_HEADERS) + "\n")
        for line in order_lines:
            f.write(line + "\n")

    with open(TICKETS_CSV, "w", encoding="utf-8", newline="") as f:
        f.write(",".join(TICKET_HEADERS) + "\n")
        for line in ticket_lines:
            f.write(line + "\n")

    return len(order_lines), len(ticket_lines)


if __name__ == "__main__":
    n_orders, n_tickets = generate()
    print(f"Generated {n_orders} orders in {ORDERS_CSV}")
    print(f"Generated {n_tickets} tickets in {TICKETS_CSV}")
