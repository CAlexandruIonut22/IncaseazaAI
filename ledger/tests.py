from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

from django.conf import settings
from django.db import connections
from django.db.models import Sum
from django.test import TestCase, TransactionTestCase, override_settings

from .actions import record
from .imports import inspect_upload, read_file, stage
from .management.commands.seed_demo import seed
from .models import Activity, Company, Invoice, Payment, Promise, User
from .rules import draft, rows_for, totals

CSV = (settings.BASE_DIR / "examples/facturi.csv").read_bytes()


class ImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            company=Company.objects.create(name="Test"), username="ioana", manager=True
        )

    def upload(self, data=CSV):
        batch = stage(self.user, "facturi.csv", data)
        return inspect_upload(self.user, batch.id, save=True)

    def test_repeat(self):
        self.assertTrue(self.upload().saved)
        self.assertEqual([r["status"] for r in self.upload().results], ["duplicat"] * 3)
        self.assertEqual(Invoice.objects.count(), 3)
        self.assertEqual(Invoice.objects.aggregate(Sum("total"))["total__sum"], 235000)

    def test_atomic(self):
        for value in (b"0,00", b"1,300", b"1.300,00"):
            batch = self.upload(CSV.replace(b"400,00", value))
            self.assertFalse(batch.saved)
            self.assertEqual(batch.results[-1]["line"], 4)
            self.assertFalse(Invoice.objects.exists())

    def test_limits(self):
        for data in (b"a" * 5242881, CSV.replace(b"Delta", b"=2"), CSV * 1700):
            with self.assertRaises(ValueError):
                read_file("a.csv", data)
        with self.assertRaises(ValueError):
            read_file("a.xlsx", b"bad")


DAY = date(2027, 3, 10)


@override_settings(DEMO_DATE="2027-03-10")
class FlowTests(TestCase):
    def setUp(self):
        self.user = seed()
        self.delta = Invoice.objects.get(number="101")
        self.nord = Invoice.objects.get(number="102")
        self.data = {
            "action": "pay",
            "date": DAY.isoformat(),
            "value": "250",
            "token": uuid4(),
        }

    def rows(self, day=DAY):
        return rows_for(self.user, day)

    def test_i1(self):
        seed()
        for data, expected in [
            (CSV, "duplicat"),
            (CSV.replace(b"1200", b"1300"), "conflict"),
        ]:
            batch = stage(self.user, "a.csv", data)
            self.assertEqual(
                inspect_upload(self.user, batch.id, save=True).results[0]["status"],
                expected,
            )
        self.assertEqual(Payment.objects.get().value, 20000)
        self.assertEqual(Invoice.objects.count(), 3)

    def test_i2(self):
        rows = self.rows()
        self.assertEqual([r.customer.name for r in rows if r.eligible], ["Nord"])
        summary = totals(rows)
        self.assertEqual(
            [summary[k] for k in ("overdue", "forecast", "disputed")],
            [215000, 60000, 40000],
        )
        self.assertEqual(
            draft(rows[:1]),
            "Bună ziua, pentru factura F-102, scadentă pe 05.03.2027, figurează un sold de 750 lei. Ne puteți confirma data estimată a plății? Mulțumim.",
        )

    def test_i3_void(self):
        for _ in range(2):
            record(self.user, self.delta.id, self.data)
        self.assertEqual(self.rows()[1].balance, 75000)
        self.assertEqual(totals(self.rows())["forecast"], 35000)
        p = Payment.objects.get(token=self.data["token"])
        record(
            self.user,
            self.delta.id,
            {"action": "void", "token": uuid4(), "payment": p.id, "note": "Corecție"},
        )
        self.assertEqual(totals(self.rows())["forecast"], 60000)
        self.assertEqual(totals(self.rows())["overdue"], 215000)
        self.assertTrue(Activity.objects.filter(kind="Plată anulată").exists())

    def test_i4(self):
        for day, expected in [
            ("2027-04-08", 60000),
            ("2027-04-09", 0),
            ("2027-03-10", 60000),
        ]:
            record(
                self.user,
                self.delta.id,
                {"action": "promise", "date": day, "value": "600", "token": uuid4()},
            )
            self.assertEqual(totals(self.rows())["forecast"], expected)
            self.assertEqual(Promise.objects.filter(state="active").count(), 1)

    def test_i5(self):
        rows = self.rows(date(2027, 3, 16))
        self.assertEqual([r.state for r in rows], ["late", "call", "dispute"])
        self.assertEqual(totals(rows)["forecast"], 0)

    def test_dispute(self):
        for action in ("open", "close"):
            record(
                self.user,
                self.delta.id,
                {"action": action, "token": uuid4(), "note": "Clarificare"},
            )
            self.assertEqual(totals(self.rows())["forecast"], 0)
        self.assertTrue(self.rows()[0].eligible)

    def test_invalid_payments(self):
        for change in ({"value": "1001"}, {"value": "0"}, {"date": "2027-03-11"}):
            with self.assertRaises(ValueError):
                record(self.user, self.delta.id, self.data | change)


@override_settings(DEMO_DATE="2027-03-10")
class ConcurrentPayments(TransactionTestCase):
    def test_concurrent(self):
        user = seed()
        pk = Invoice.objects.get(number="102").id

        def pay(token):
            try:
                return record(
                    user,
                    pk,
                    {
                        "action": "pay",
                        "date": "2027-03-10",
                        "value": "500",
                        "token": token,
                    },
                )
            except ValueError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(pay, [uuid4(), uuid4()])), 1)
        self.assertEqual(Payment.objects.filter(invoice_id=pk).count(), 1)

    # Separate database transactions above exercise real PostgreSQL row locks.


@override_settings(DEMO_DATE="2027-03-10")
class ViewTests(TestCase):
    def setUp(self):
        self.client.defaults["HTTP_X_FORWARDED_PROTO"] = "https"
        self.user = seed()
        self.client.force_login(self.user)
        self.nord = Invoice.objects.get(number="102")
        self.base = f"/clienti/{self.nord.customer_id}"

    def test_i6(self):
        signed = self.client.get(
            self.base + "/mesaj?factura=" + str(self.nord.id)
        ).context["signed"]
        record(
            self.user,
            self.nord.id,
            {"action": "pay", "value": "750", "date": "2027-03-10", "token": uuid4()},
        )
        response = self.client.post(
            self.base + "/verifica", {"signed": signed, "action": "copy"}
        )
        self.assertEqual(response.status_code, 409)
        self.assertIn("0 lei", response.json()["error"])
        self.assertFalse(any(r.eligible for r in rows_for(self.user, DAY)))

    def test_i7(self):
        other = User.objects.create(
            username="alta", company=Company.objects.create(name="B")
        )
        self.client.force_login(other)
        count = Activity.objects.count()
        resp = self.client.post(
            f"/facturi/{self.nord.id}",
            {"action": "pay", "value": "200", "date": "2027-03-10", "token": uuid4()},
        )
        self.assertEqual(resp.status_code, 404)
        self.assertEqual(Activity.objects.count(), count)
        self.assertEqual(self.client.get(self.base).status_code, 404)
        self.assertNotContains(self.client.get("/export"), "Nord")
        self.assertEqual(self.client.get("/import").status_code, 403)
        self.assertEqual(self.client.get("/echipa").status_code, 403)

    def test_contact(self):
        signed = self.client.get(
            self.base + "/mesaj?factura=" + str(self.nord.id)
        ).context["signed"]
        for action, count in (("copy", 1), ("contact", 0)):
            self.assertTrue(
                self.client.post(
                    self.base + "/verifica", {"signed": signed, "action": action}
                ).json()["ok"]
            )
            self.assertEqual(totals(rows_for(self.user, DAY))["calls"], count)
        self.assertEqual(totals(rows_for(self.user, date(2027, 3, 11)))["calls"], 1)

    def test_operator(self):
        operator = User.objects.create(username="p", company=self.user.company)
        self.client.force_login(operator)
        url = f"/facturi/{self.nord.id}"
        self.assertEqual(
            self.client.post(
                url,
                {"action": "void", "note": "Anulare", "payment": 1, "token": uuid4()},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                url, {"action": "note", "note": "Revin mâine", "token": uuid4()}
            ).status_code,
            302,
        )
        self.assertEqual(self.client.get("/import").status_code, 403)

    def test_combined(self):
        other = Invoice.objects.create(
            company=self.user.company,
            customer=self.nord.customer,
            series="N",
            number="1",
            issued=self.nord.issued,
            due=self.nord.due,
            total=54321,
        )
        response = self.client.get(
            self.base + "/mesaj", {"factura": [self.nord.id, other.id]}
        )
        self.assertContains(response, "1.293,21 lei")
        self.assertContains(response, "N-1")

    def test_fulfilled_and_void(self):
        inv = Invoice.objects.get(number="101")
        record(
            self.user,
            inv.id,
            {"action": "pay", "date": "2027-03-10", "value": "600", "token": uuid4()},
        )
        self.assertEqual(Promise.objects.get().state, "fulfilled")
        record(
            self.user,
            inv.id,
            {
                "action": "void",
                "payment": Payment.objects.latest("id").id,
                "note": "Corecție",
                "token": uuid4(),
            },
        )
        self.assertEqual(Promise.objects.get().state, "active")

    def test_excel_cells(self):
        from io import BytesIO

        from openpyxl import Workbook

        book = Workbook()
        sheet = book.active
        for line in CSV.decode().splitlines():
            sheet.append(line.split(";"))
        sheet["G2"] = 1200
        data = BytesIO()
        book.save(data)
        batch = stage(self.user, "a.xlsx", data.getvalue())
        self.assertTrue(inspect_upload(self.user, batch.id, save=True).saved)
        sheet["G2"] = "=600+600"
        data = BytesIO()
        book.save(data)
        with self.assertRaisesRegex(ValueError, "formulă"):
            read_file("a.xlsx", data.getvalue())
