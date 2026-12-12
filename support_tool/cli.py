"""Dependency-free CLI for Daily Brew's "Where is my order?" support tool."""

import argparse
import os
import sys

# Ensure sibling imports work when invoked as `python support_tool/cli.py`.
THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

import store  # noqa: E402


def _print_order_row(o):
    flags = []
    if o.get("flag_stale_shipped"):
        flags.append(f"FLAG:>7d_SHIPPED({o['age_days_proxy']}d via created_at proxy)")
    if o.get("direct_match"):
        flags.append("MATCH")
    flag_str = f"  [{' | '.join(flags)}]" if flags else ""
    courier_awb = f"{o['courier']} / {o['awb']}" if o["courier"] or o["awb"] else "unassigned"
    print(
        f"  - {o['created_at']} | {o['order_id']} | {o['status'].upper():9s} | "
        f"{courier_awb} | {o['items']} | Rs.{o['total']}{flag_str}"
    )


def cmd_search(conn, query, ref_date=None):
    res = store.search_customer_orders(conn, query, ref_date=ref_date)
    if not res["customers"]:
        print(f"No orders found matching '{query}'.")
        return 1

    for cust in res["customers"]:
        flags = []
        if cust["flag_multi_open_tickets"]:
            flags.append(f"FLAG:>1_OPEN_TICKETS({cust['open_ticket_count']})")
        flag_banner = f"  [{' | '.join(flags)}]" if flags else ""
        print(
            f"\nCustomer: {cust['customer_name']} ({cust['customer_phone']}) "
            f"| Orders: {len(cust['orders'])} (newest first) "
            f"| Open tickets: {cust['open_ticket_count']}{flag_banner}"
        )
        for o in cust["orders"]:
            _print_order_row(o)
    return 0


def cmd_tickets(conn, ref_date=None, limit=None):
    items = store.get_open_tickets_view(conn, ref_date=ref_date)
    if limit is not None:
        items = items[:limit]
    if not items:
        print("No open tickets found.")
        return 0

    ref_dt = store.parse_ref_date(ref_date)
    print(f"\nOpen Tickets ({len(items)}) [ref_date={ref_dt.isoformat()}, proxy=created_at]:")
    for item in items:
        t = item["ticket"]
        lo = item["latest_order"]
        flags = []
        if item["flag_multi_open_tickets"]:
            flags.append(f"FLAG:>1_OPEN_TICKETS({item['open_ticket_count']})")
        if item["flag_stale_shipped"]:
            flags.append(f"FLAG:>7d_SHIPPED({lo['age_days_proxy']}d via created_at proxy)")
        flag_str = f" [{' | '.join(flags)}]" if flags else ""

        print(f"\n[{t['ticket_id']}] {t['created_at']} | {t['channel']} | phone={t['customer_phone']}{flag_str}")
        print(f"  Message: {t['message']}")
        if lo:
            print(
                f"  Latest Order: {lo['order_id']} ({lo['created_at']}) | "
                f"status={lo['status'].upper()} | courier={lo['courier'] or '-'} | "
                f"awb={lo['awb'] or '-'} | {lo['items']}"
            )
        else:
            print("  Latest Order: None found")
        print(f"  Suggested Reply: {item['suggested_reply']}")
    return 0


def cmd_flags(conn, ref_date=None, limit=25):
    ref_dt = store.parse_ref_date(ref_date)
    stale = store.get_stale_shipped_orders(conn, ref_date=ref_dt)
    multi = store.get_multi_ticket_customers(conn)

    print(f"\n=== Operational Flags (ref_date={ref_dt.isoformat()}) ===")
    print("Note: 'shipped > 7 days' uses created_at as proxy because schema has no shipped_at.")

    print(f"\n1) Shipped orders > 7 days old and not delivered: {len(stale)} found")
    shown = stale[:limit] if limit else stale
    for o in shown:
        print(
            f"  - {o['order_id']} | phone={o['customer_phone']} ({o['customer_name']}) | "
            f"created_at={o['created_at']} | age_proxy={o['age_days_proxy']}d | "
            f"{o['courier']} / {o['awb']}"
        )
    if limit and len(stale) > limit:
        print(f"  ... showing {limit} of {len(stale)} (pass --limit 0 to show all)")

    print(f"\n2) Customers with > 1 open ticket: {len(multi)} found")
    for c in multi:
        print(
            f"  - phone={c['customer_phone']} | open_tickets={c['open_count']} | "
            f"tickets=[{c['ticket_ids']}]"
        )
    return 0


def cmd_reply(conn, ticket_id, message=None, edit=False, ref_date=None, outbox_path=store.DEFAULT_OUTBOX_PATH):
    detail = store.get_ticket_detail(conn, ticket_id, ref_date=ref_date)
    if not detail:
        print(f"Ticket '{ticket_id}' not found.")
        return 1

    t = detail["ticket"]
    lo = detail["latest_order"]
    suggested = detail["suggested_reply"]

    print(f"\nTicket {t['ticket_id']} ({t['status']}, {t['channel']}) | phone={t['customer_phone']}")
    print(f"Customer Message: {t['message']}")
    if lo:
        print(
            f"Latest Order: {lo['order_id']} ({lo['created_at']}) | "
            f"status={lo['status'].upper()} | {lo['courier'] or '-'} / {lo['awb'] or '-'}"
        )
    else:
        print("Latest Order: None found")
    print(f"\nSuggested Reply:\n  {suggested}")

    final_reply = message
    if final_reply is None or edit:
        print("\nEdit reply below (press Enter with empty input to use the suggested reply, or type 'cancel' to abort):")
        user_input = input("> ").strip()
        if user_input.lower() == "cancel":
            print("Cancelled. Nothing saved.")
            return 0
        final_reply = user_input if user_input else suggested

    record = store.save_simulated_send(conn, t, lo, final_reply, outbox_path=outbox_path)
    print("\n[SIMULATED SEND — NOT DELIVERED EXTERNALLY]")
    print(f"Saved locally for ticket {record['ticket_id']} (order {record['order_id'] or 'N/A'}) at {record['sent_at']}.")
    print(f"Reply text: {record['reply_text']}")
    return 0


def cmd_sends(conn, limit=20):
    rows = store.list_simulated_sends(conn, limit=limit)
    if not rows:
        print("No simulated sends recorded yet.")
        return 0
    print(f"\nRecorded Simulated Sends (latest {len(rows)}, local-only):")
    for r in rows:
        print(
            f"  - [{r['sent_at']}] ticket={r['ticket_id']} | order={r['order_id'] or 'N/A'} "
            f"({r['order_status']}) | mode={r['mode']}\n    {r['reply_text']}"
        )
    return 0


def interactive_loop(conn, ref_date=None):
    print("Daily Brew Support Tool (Local CLI — Simulated Sends Only)")
    while True:
        print(
            "\nMenu:\n"
            "  1) Search orders (phone / order ID / AWB)\n"
            "  2) View open tickets & suggested replies\n"
            "  3) Edit & save simulated reply for a ticket\n"
            "  4) View operational flags\n"
            "  5) View saved simulated sends\n"
            "  q) Quit"
        )
        choice = input("Select> ").strip().lower()
        if choice == "1":
            q = input("Enter phone, order ID, or AWB: ").strip()
            cmd_search(conn, q, ref_date=ref_date)
        elif choice == "2":
            cmd_tickets(conn, ref_date=ref_date)
        elif choice == "3":
            tid = input("Enter ticket ID (e.g. T501): ").strip()
            cmd_reply(conn, tid, edit=True, ref_date=ref_date)
        elif choice == "4":
            cmd_flags(conn, ref_date=ref_date)
        elif choice == "5":
            cmd_sends(conn)
        elif choice in ("q", "quit", "exit"):
            break
        else:
            print("Invalid choice.")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Daily Brew internal 'Where is my order?' support CLI (offline, local SQLite)."
    )
    parser.add_argument(
        "--ref-date",
        default=None,
        help="Reference ISO date/datetime for >7d shipped flag (e.g. 2026-11-29T12:00:00). Defaults to now.",
    )
    sub = parser.add_subparsers(dest="command")

    p_search = sub.add_parser("search", help="Search by phone, order ID, or AWB (newest first).")
    p_search.add_argument("query", help="Customer phone, order ID, or AWB.")

    p_tickets = sub.add_parser("tickets", help="List open tickets with latest order and suggested reply.")
    p_tickets.add_argument("--limit", type=int, default=None, help="Max open tickets to display.")

    p_flags = sub.add_parser("flags", help="Show >7d shipped orders (created_at proxy) and >1 open-ticket customers.")
    p_flags.add_argument("--limit", type=int, default=25, help="Max stale shipped rows to print (0 = all).")

    p_reply = sub.add_parser("reply", help="Review/edit suggested reply and save a simulated send locally.")
    p_reply.add_argument("--ticket", required=True, help="Ticket ID (e.g. T501).")
    p_reply.add_argument("--message", default=None, help="Edited reply text to save non-interactively.")
    p_reply.add_argument("--edit", action="store_true", help="Prompt interactively to edit reply.")
    p_reply.add_argument("--outbox", default=store.DEFAULT_OUTBOX_PATH, help="Local JSONL path for simulated sends.")

    p_sends = sub.add_parser("sends", help="Show locally saved simulated sends.")
    p_sends.add_argument("--limit", type=int, default=20, help="Max records to show.")

    sub.add_parser("interactive", help="Start interactive menu.")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    conn = store.connect_and_sync()
    try:
        if args.command == "search":
            return cmd_search(conn, args.query, ref_date=args.ref_date)
        if args.command == "tickets":
            return cmd_tickets(conn, ref_date=args.ref_date, limit=args.limit)
        if args.command == "flags":
            return cmd_flags(conn, ref_date=args.ref_date, limit=args.limit)
        if args.command == "reply":
            return cmd_reply(
                conn,
                args.ticket,
                message=args.message,
                edit=args.edit,
                ref_date=args.ref_date,
                outbox_path=args.outbox,
            )
        if args.command == "sends":
            return cmd_sends(conn, limit=args.limit)
        interactive_loop(conn, ref_date=args.ref_date)
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
