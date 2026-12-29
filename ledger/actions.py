from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404

from . import clock
from .imports import amount, as_date
from .models import Activity, Dispute, Invoice, Payment, Promise
from .rules import evaluate, money, remaining


def required(text):
    if not text.strip() or len(text) > 500:
        raise ValueError("Completează explicația în maximum 500 de caractere.")
    return text.strip()


@transaction.atomic
def record(user, pk, data, when=None):
    invoice = get_object_or_404(
        Invoice.objects.select_for_update(),
        company=user.company,
        customer__company=user.company,
        pk=pk,
    )
    now = when or clock.now()
    day = now.date()
    try:
        token = UUID(str(data.get("token", "")))
    except ValueError:
        raise ValueError("Reîncarcă pagina înainte de salvare.")
    if Activity.objects.filter(token=token, invoice=invoice).exists():
        return False
    if Activity.objects.filter(token=token).exists():
        raise ValueError("Operațiune nevalidă. Reîncarcă pagina.")
    row = evaluate(invoice, day)
    action = data.get("action")
    note = data.get("note", "")
    invoice.version += 1
    if action in ("pay", "promise"):
        value = amount(data.get("value", "").strip())
        date = as_date(data.get("date", ""))
        if value > row.balance:
            raise ValueError(f"Suma depășește soldul actual de {money(row.balance)}.")
        if action == "pay":
            if date > day or date < invoice.issued:
                raise ValueError(
                    "Data plății trebuie să fie între emitere și ziua de azi."
                )
            Payment.objects.create(
                invoice=invoice,
                value=value,
                date=date,
                token=token,
                author=user,
                version=invoice.version,
            )
            kind, note = "Plată înregistrată", f"{money(value)} pe {date:%d.%m.%Y}"
        else:
            if date < day or row.dispute:
                raise ValueError(
                    "Alege o dată de azi înainte și rezolvă orice dispută deschisă."
                )
            invoice.promises.filter(state__in=["active", "fulfilled"]).update(
                state="replaced"
            )
            Promise.objects.create(
                invoice=invoice,
                value=value,
                date=date,
                created=now,
                version=invoice.version,
            )
            kind, note = "Promisiune de plată", f"{money(value)} pentru {date:%d.%m.%Y}"
    elif action == "void":
        if not user.manager:
            raise PermissionDenied
        reason = required(note)
        payment = get_object_or_404(
            Payment, invoice=invoice, pk=int(data.get("payment", "0")), voided=None
        )
        payment.voided, payment.void_reason = now, reason
        payment.save()
        kind, note = (
            "Plată anulată",
            f"{money(payment.value)} din {payment.date:%d.%m.%Y}. {reason}",
        )
    elif action == "open" and not row.dispute and row.balance:
        note = required(note)
        Dispute.objects.create(invoice=invoice, reason=note, opened=now)
        kind = "Dispută deschisă"
    elif action == "close" and row.dispute:
        note = required(note)
        row.dispute.closed, row.dispute.resolution = now, note
        row.dispute.save()
        if row.promise:
            row.promise.state = "reconfirm"
            row.promise.save()
            note += " Înregistrează din nou promisiunea după reconfirmare."
        kind = "Dispută rezolvată"
    elif action == "note":
        kind, note = "Notă", required(note)
    else:
        raise ValueError("Starea facturii s-a schimbat. Verifică istoricul.")
    if action in ("pay", "void"):
        promise = invoice.promises.filter(state__in=["active", "fulfilled"]).first()
        if promise:
            promise.state = (
                "active" if remaining(promise, invoice.payments.all()) else "fulfilled"
            )
            promise.save()
    invoice.save(update_fields=["version"])
    Activity.objects.create(
        invoice=invoice,
        customer=invoice.customer,
        author=user,
        kind=kind,
        note=note,
        when=now,
        version=invoice.version,
        token=token,
    )
    return True
