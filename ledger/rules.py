from dataclasses import dataclass
from datetime import timedelta

from .models import Activity, Invoice


def money(bani):
    value, cents = divmod(bani, 100)
    return f"{value:,}".replace(",", ".") + (f",{cents:02}" if cents else "") + " lei"


def remaining(promise, payments):
    return max(
        0,
        promise.value
        - sum(
            p.value for p in payments if not p.voided and p.version > promise.version
        ),
    )


@dataclass
class Row:
    invoice: Invoice
    balance: int
    days: int
    promise: object
    left: int
    dispute: object
    state: str
    label: str
    estimate: int

    @property
    def eligible(self):
        return self.state in ("late", "call")

    @property
    def customer(self):
        return self.invoice.customer


def evaluate(i, day, contacted=False):
    paid = [p for p in i.payments.all() if not p.voided]
    balance = i.total - sum(p.value for p in paid)
    days = max(0, (day - i.due).days) if balance else 0
    promise = next((p for p in i.promises.all() if p.state == "active"), None)
    dispute = next((d for d in i.disputes.all() if not d.closed), None)
    left = min(balance, remaining(promise, paid)) if promise else 0
    estimate = (
        left
        if promise and not dispute and day <= promise.date < day + timedelta(days=30)
        else 0
    )
    if not balance:
        state, label = "paid", "Achitată"
    elif dispute:
        state, label = "dispute", "În dispută"
    elif promise and promise.date >= day:
        state, label = "promised", "Promis pe " + promise.date.strftime("%d.%m")
    elif not days:
        state, label = "future", "Scadentă azi" if day == i.due else "Nescadentă"
    elif contacted:
        state, label = "contacted", "Contactat azi"
    elif promise:
        state, label = "late", "Promisiune expirată"
    else:
        state, label = "call", "De contactat"
    return Row(i, balance, days, promise, left, dispute, state, label, estimate)


def rows_for(user, day, customer=None, ids=None, lock=False):
    query = Invoice.objects.filter(company=user.company, customer__company=user.company)
    if customer:
        query = query.filter(customer=customer)
    if ids is not None:
        query = query.filter(pk__in=ids)
    if lock:
        query = query.select_for_update(of=("self",))
    invoices = list(
        query.select_related("customer")
        .order_by("pk")
        .prefetch_related("payments", "promises", "disputes")
    )
    contacted = set(
        Activity.objects.filter(
            customer__company=user.company, kind="Contactat", when__date=day
        ).values_list("customer_id", flat=True)
    )
    result = [evaluate(i, day, i.customer_id in contacted) for i in invoices]
    rank = ["late", "call", "promised", "dispute", "contacted", "future", "paid"]
    result.sort(
        key=lambda r: (rank.index(r.state), -r.days, -r.balance, r.invoice.number)
    )
    grouped = {}
    for r in result:
        grouped.setdefault(r.customer.id, []).append(r)
    return [r for group in grouped.values() for r in group]


def totals(rows):
    return {
        "overdue": sum(r.balance for r in rows if r.days),
        "disputed": sum(r.balance for r in rows if r.dispute),
        "forecast": sum(r.estimate for r in rows),
        "due_count": sum(bool(r.days) for r in rows),
        "dispute_count": sum(bool(r.dispute and r.balance) for r in rows),
        "forecast_count": sum(bool(r.estimate) for r in rows),
        "calls": len({r.customer.id for r in rows if r.eligible}),
    }


def draft(rows):
    if not rows or not all(r.eligible for r in rows):
        raise ValueError("Selectează doar facturi de contactat.")
    if len({r.customer.id for r in rows}) != 1:
        raise ValueError("Selectează facturi pentru același client.")
    suffix = " Ne puteți confirma data estimată a plății? Mulțumim."
    if len(rows) == 1:
        r = rows[0]
        msg = f"Bună ziua, pentru factura {r.invoice}, scadentă pe {r.invoice.due:%d.%m.%Y}, figurează un sold de {money(r.balance)}."
        if r.state == "late":
            msg += (
                f" Plata promisă pentru {r.promise.date:%d.%m.%Y} a rămas neconfirmată."
            )
    else:
        details = ", ".join(
            f"{r.invoice} ({money(r.balance)}, scadență {r.invoice.due:%d.%m.%Y})"
            for r in rows
        )
        msg = f"Bună ziua, avem de încasat {money(sum(r.balance for r in rows))} pentru facturile {details}."
        if any(r.state == "late" for r in rows):
            msg += " Termenul de plată promis a trecut."
    return msg + suffix
