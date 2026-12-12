"""Offline standard-library unit tests for Part C support_tool."""

import csv
import os
import sys
import tempfile
import unittest

THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if THIS_DIR not in sys.path:
    sys.path.insert(0, THIS_DIR)

import generate_data  # noqa: E402
import store  # noqa: E402


class TestSupportTool(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test.db")
        self.outbox_path = os.path.join(self.tmpdir.name, "outbox.jsonl")
        self.conn = store.connect_and_sync(
            db_path=self.db_path,
            orders_csv=generate_data.ORDERS_CSV,
            tickets_csv=generate_data.TICKETS_CSV,
            force_reload=True,
        )

    def tearDown(self):
        self.conn.close()
        self.tmpdir.cleanup()

    def test_starter_rows_preserved_and_counts(self):
        with open(generate_data.ORDERS_CSV, encoding="utf-8", newline="") as f:
            order_lines = [line.rstrip("\r\n") for line in f if line.strip()]
        with open(generate_data.TICKETS_CSV, encoding="utf-8", newline="") as f:
            ticket_lines = [line.rstrip("\r\n") for line in f if line.strip()]

        self.assertEqual(len(order_lines) - 1, 1000)
        for idx, expected in enumerate(generate_data.STARTER_ORDER_LINES, start=1):
            self.assertEqual(order_lines[idx], expected)

        self.assertGreaterEqual(len(ticket_lines) - 1, 10)
        for idx, expected in enumerate(generate_data.STARTER_TICKET_LINES, start=1):
            self.assertEqual(ticket_lines[idx], expected)

        with open(generate_data.ORDERS_CSV, encoding="utf-8", newline="") as f:
            ids = [r["order_id"] for r in csv.DictReader(f)]
        self.assertEqual(len(ids), len(set(ids)), "Order IDs must be unique")

    def test_search_phone_order_id_awb_newest_first(self):
        # Asha R (9876500011) has DB10233 (Nov 25) and DB10231 (Nov 20).
        by_phone = store.search_customer_orders(self.conn, "9876500011", ref_date="2026-11-29T12:00:00")
        by_order = store.search_customer_orders(self.conn, "DB10231", ref_date="2026-11-29T12:00:00")
        by_order_lower = store.search_customer_orders(self.conn, "db10231", ref_date="2026-11-29T12:00:00")
        by_awb = store.search_customer_orders(self.conn, "DL883201", ref_date="2026-11-29T12:00:00")
        by_awb_lower = store.search_customer_orders(self.conn, "dl883201", ref_date="2026-11-29T12:00:00")

        for res in (by_phone, by_order, by_order_lower, by_awb, by_awb_lower):
            self.assertEqual(len(res["customers"]), 1)
            orders = res["customers"][0]["orders"]
            self.assertGreaterEqual(len(orders), 2)
            self.assertEqual([o["order_id"] for o in orders[:2]], ["DB10233", "DB10231"])

    def test_search_query_plan_uses_indexes(self):
        search_plan = [
            row["detail"]
            for row in self.conn.execute(
                f"EXPLAIN QUERY PLAN {store.SEARCH_CUSTOMERS_SQL}",
                ("9876500011", "DB10231", "DL883201"),
            ).fetchall()
        ]
        joined_search = " | ".join(search_plan)
        self.assertNotIn("SCAN orders", joined_search)
        self.assertIn("idx_orders_phone_created", joined_search)
        self.assertIn("sqlite_autoindex_orders_1", joined_search)
        self.assertIn("idx_orders_awb", joined_search)

        orders_plan = [
            row["detail"]
            for row in self.conn.execute(
                f"EXPLAIN QUERY PLAN {store.CUSTOMER_ORDERS_SQL}",
                ("9876500011",),
            ).fetchall()
        ]
        joined_orders = " | ".join(orders_plan)
        self.assertNotIn("SCAN orders", joined_orders)
        self.assertIn("idx_orders_phone_created", joined_orders)

    def test_all_statuses_suggested_replies_and_flags(self):
        open_views = store.get_open_tickets_view(self.conn, ref_date="2026-11-29T12:00:00")
        statuses_seen = {v["latest_order"]["status"] for v in open_views if v["latest_order"]}
        self.assertEqual(statuses_seen, {"packed", "shipped", "delivered", "returned"})

        # Verify both >7d shipped flag and <=7d shipped non-flag with ref_date 2026-11-29.
        stale = store.get_stale_shipped_orders(self.conn, ref_date="2026-11-29T12:00:00")
        stale_ids = {o["order_id"] for o in stale}
        self.assertIn("DB10231", stale_ids)   # Nov 20 shipped -> 9.07d
        self.assertIn("DB20002", stale_ids)   # Nov 17 shipped -> 12.11d
        self.assertNotIn("DB20003", stale_ids)  # Nov 27 shipped -> 1.94d

        # Verify multi-open-ticket customer flag.
        multi = store.get_multi_ticket_customers(self.conn)
        multi_phones = {c["customer_phone"] for c in multi}
        self.assertIn("9876500044", multi_phones)
        self.assertIn("9876500055", multi_phones)

    def test_simulated_send_saves_edited_reply_locally(self):
        detail = store.get_ticket_detail(self.conn, "T501", ref_date="2026-11-29T12:00:00")
        self.assertIsNotNone(detail)
        edited = "Hi Asha R, edited local test reply for DB10233."
        rec = store.save_simulated_send(
            self.conn,
            detail["ticket"],
            detail["latest_order"],
            edited,
            outbox_path=self.outbox_path,
            sent_at="2026-11-29T12:05:00",
        )
        self.assertEqual(rec["mode"], "SIMULATED_LOCAL_ONLY")
        self.assertFalse(rec["external_delivery"])
        saved = store.list_simulated_sends(self.conn)
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["reply_text"], edited)
        self.assertTrue(os.path.exists(self.outbox_path))


if __name__ == "__main__":
    unittest.main(verbosity=2)
