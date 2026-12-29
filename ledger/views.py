import csv
from collections import Counter, defaultdict
from datetime import timedelta
from functools import wraps
from hashlib import sha256
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import clock
from .actions import record
from .imports import FIELDS, inspect_upload, stage
from .models import Activity, Customer, Invoice, LoginCounter, Upload, User
from .rules import draft, money, rows_for, totals


def context(request):
    return {
        "today": clock.today(),
        "demo": settings.LOCAL and bool(settings.DEMO_DATE),
        "local": settings.LOCAL,
        "section": request.path.split("/")[1],
    }


def manager(view):
    @wraps(view)
    @login_required
    def protected(request, *args, **kwargs):
        if not request.user.manager:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return protected


@transaction.atomic
def permitted(key):
    now = timezone.now()
    cutoff = now - timedelta(minutes=10)
    LoginCounter.objects.filter(started__lt=cutoff).delete()
    counter, _ = LoginCounter.objects.select_for_update().get_or_create(
        key=key, defaults={"started": now}
    )
    if counter.attempts >= 8:
        return False
    counter.attempts = F("attempts") + 1
    counter.save()
    return True


@never_cache
def signin(request):
    if request.user.is_authenticated:
        return redirect("today")
    form = AuthenticationForm(request)
    if request.method == "POST":
        if request.POST.get("demo") and settings.LOCAL:
            user = User.objects.filter(
                username="demo", company__name="Atelier Demo", is_active=True
            ).first()
            if user:
                login(request, user)
                return redirect("today")
            messages.error(
                request, "Pornește demonstrația cu python manage.py seed_demo."
            )
        else:
            key = sha256(request.META.get("REMOTE_ADDR", "").encode()).hexdigest()
            if permitted(key):
                form = AuthenticationForm(request, data=request.POST)
                if form.is_valid():
                    login(request, form.get_user())
                    LoginCounter.objects.filter(key=key).delete()
                    return redirect("today")
            else:
                messages.error(request, "Prea multe încercări. Revino în 10 minute.")
    return render(request, "login.html", {"form": form})


@require_POST
def signout(request):
    logout(request)
    return redirect("signin")


STATES = {
    "call": "De contactat",
    "promised": "Cu promisiune",
    "late": "Promisiune expirată",
    "dispute": "În dispută",
    "contacted": "Contactat azi",
    "paid": "Achitată",
    "future": "Nescadentă",
}


def filtered(request, rows):
    q = request.GET.get("q", "").strip().casefold()
    state = request.GET.get("stare", "")
    days = request.GET.get("zile", "")
    return [
        r
        for r in rows
        if q in f"{r.customer.name} {r.customer.code} {r.invoice}".casefold()
        and (not state or r.state == state or (state == "call" and r.eligible))
        and (
            not days
            or (days == "1" and 1 <= r.days <= 7)
            or (days == "8" and 8 <= r.days <= 30)
            or (days == "31" and r.days > 30)
        )
    ]


@login_required
def dashboard(request, all_invoices=False):
    data = rows_for(request.user, clock.today())
    rows = data if all_invoices else [r for r in data if r.days]
    next_day = min(
        (
            r.promise.date
            for r in data
            if r.promise and not r.dispute and r.promise.date >= clock.today()
        ),
        default=None,
    )
    return render(
        request,
        "dashboard.html",
        {
            "rows": filtered(request, rows),
            "full": all_invoices,
            "empty": not data,
            "states": STATES,
            "next_day": next_day,
            **totals(data),
        },
    )


@login_required
def clients(request):
    groups = defaultdict(list)
    for r in filtered(request, rows_for(request.user, clock.today())):
        groups[r.customer].append(r)
    return render(
        request,
        "clients.html",
        {
            "groups": [
                (c, len(rs), sum(r.balance for r in rs), rs[0])
                for c, rs in groups.items()
            ]
        },
    )


@login_required
def customer(request, pk):
    c = get_object_or_404(Customer, company=request.user.company, pk=pk)
    rows = rows_for(request.user, clock.today(), customer=c)
    last = c.events.exclude(
        kind__in=["Factură importată", "Plată înregistrată", "Plată anulată"]
    ).first()
    return render(
        request,
        "customer.html",
        {
            "customer": c,
            "rows": rows,
            "last": last,
            "balance": sum(r.balance for r in rows),
            **totals(rows),
        },
    )


@login_required
def invoice(request, pk):
    inv = get_object_or_404(
        Invoice,
        company=request.user.company,
        customer__company=request.user.company,
        pk=pk,
    )
    if request.method == "POST":
        try:
            ok = record(request.user, pk, request.POST)
            messages.success(
                request,
                "Am salvat înregistrarea."
                if ok
                else "Operațiunea a fost deja salvată.",
            )
            if request.POST.get("action") == "close":
                messages.info(
                    request,
                    "Cere reconfirmarea oricărei promisiuni înainte de a o înregistra din nou.",
                )
            return redirect("invoice", pk)
        except ValueError as exc:
            messages.error(request, str(exc))
    row = rows_for(request.user, clock.today(), ids=[pk])[0]
    return render(
        request,
        "invoice.html",
        {
            "r": row,
            "inv": inv,
            "token": uuid4(),
            "history": inv.events.select_related("author"),
            "payments": inv.payments.filter(voided=None),
            "active": request.POST.get("action", request.GET.get("actiune", "")),
        },
    )


@login_required
def forecast(request):
    day = clock.today()
    rows = rows_for(request.user, day)
    groups = defaultdict(list)
    for r in rows:
        if r.estimate:
            groups[r.promise.date].append(r)
    return render(
        request,
        "forecast.html",
        {
            "end": day + timedelta(days=29),
            "groups": [
                (d, sum(r.estimate for r in rs), rs) for d, rs in sorted(groups.items())
            ],
            "late": [
                r for r in rows if r.promise and r.promise.date < day and not r.dispute
            ],
            "suspended": [r for r in rows if r.dispute and r.left],
            "later": [
                r
                for r in rows
                if r.promise
                and r.promise.date >= day + timedelta(days=30)
                and not r.dispute
            ],
            **totals(rows),
        },
    )


def snapshot(user, rows):
    return {
        "u": user.id,
        "day": clock.today().isoformat(),
        "items": [[r.invoice.id, r.invoice.version, r.balance] for r in rows],
    }


@never_cache
@login_required
def compose(request, pk):
    c = get_object_or_404(Customer, company=request.user.company, pk=pk)
    try:
        ids = {int(i) for i in request.GET.getlist("factura")}
        if any(i <= 0 or i > 2**63 - 1 for i in ids):
            raise ValueError
    except ValueError:
        raise Http404
    rows = rows_for(request.user, clock.today(), customer=c, ids=ids)
    if len(rows) != len(ids):
        raise Http404
    try:
        text = draft(rows)
    except ValueError as exc:
        messages.error(request, str(exc))
        return redirect("customer", pk)
    return render(
        request,
        "draft.html",
        {
            "customer": c,
            "rows": rows,
            "body": text,
            "signed": signing.dumps(
                snapshot(request.user, rows), salt="draft", compress=True
            ),
        },
    )


@login_required
@require_POST
@transaction.atomic
def check_message(request, pk):
    c = get_object_or_404(
        Customer.objects.select_for_update(), company=request.user.company, pk=pk
    )
    try:
        old = signing.loads(request.POST.get("signed", ""), salt="draft", max_age=3600)
    except signing.BadSignature:
        return JsonResponse(
            {"error": "Ciorna a expirat. Regenerează mesajul."}, status=409
        )
    rows = rows_for(
        request.user,
        clock.today(),
        customer=c,
        ids=[i[0] for i in old["items"]],
        lock=True,
    )
    if (
        not rows
        or old != snapshot(request.user, rows)
        or not all(r.eligible for r in rows)
    ):
        balances = ", ".join(f"{r.invoice} – {money(r.balance)}" for r in rows)
        return JsonResponse(
            {
                "error": f"Datele s-au schimbat. Sold actual pentru {balances}. Verifică facturile și regenerează mesajul."
            },
            status=409,
        )
    if request.POST.get("action") == "contact":
        for r in rows:
            i = r.invoice
            i.version += 1
            i.save(update_fields=["version"])
            Activity.objects.create(
                customer=c,
                invoice=i,
                kind="Contactat",
                note="Contact confirmat de operator.",
                author=request.user,
                when=clock.now(),
                version=i.version,
            )
        messages.success(
            request, f"Contactul cu {c.name} a fost înregistrat pentru azi."
        )
    return JsonResponse({"ok": True})


@manager
def imports(request):
    user = request.user
    result = {}
    if request.method == "POST":
        try:
            if "file" in request.FILES:
                f = request.FILES["file"]
                if f.size > 5 * 1024**2:
                    raise ValueError("Fișierul depășește limita de 5 MB.")
                b = stage(user, f.name, f.read())
                b = inspect_upload(user, b.id)
            else:
                b = get_object_or_404(
                    Upload,
                    pk=int(request.POST.get("batch", "0")),
                    author=user,
                    company=user.company,
                )
                if not b.saved and b.created < timezone.now() - timedelta(hours=1):
                    b.delete()
                    raise ValueError(
                        "Previzualizarea a expirat. Alege din nou fișierul."
                    )
                mapping = {k: int(request.POST.get(k, "-1")) for k in FIELDS}
                confirm = (
                    request.POST.get("action") == "save"
                    and mapping == b.mapping
                    and bool(b.results)
                )
                b = inspect_upload(user, b.id, mapping, confirm)
            if b.saved:
                count = sum(r["status"] == "nouă" for r in b.results)
                messages.success(
                    request,
                    f"Import finalizat. Facturi adăugate – {count}. Duplicate ignorate – {len(b.results) - count}.",
                )
                return redirect("invoices")
            counts = Counter(r["status"] for r in b.results)
            result = {
                "batch": b,
                "fields": [(k, b.mapping[k]) for k in FIELDS],
                "headers": b.rows[0][1],
                "preview": list(zip(b.rows[1:6], b.results[:5])),
                "errors": [r for r in b.results if r["reason"]],
                "new": counts["nouă"],
                "duplicates": counts["duplicat"],
                "conflicts": counts["conflict"],
                "invalid": counts["eroare"],
            }
        except (ValueError, Upload.DoesNotExist) as exc:
            messages.error(request, str(exc) or "Import invalid.")
    result["recent"] = (
        Upload.objects.filter(company=user.company, saved=True)
        .select_related("author")
        .order_by("-created")[:10]
    )
    return render(request, "imports.html", result)


@login_required
def export(request):
    response = HttpResponse(
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="registru.csv"'},
    )
    response.write("\ufeff")
    out = csv.writer(response, delimiter=";")
    out.writerow(
        [
            "cod",
            "client",
            "factura",
            "scadenta",
            "total",
            "sold",
            "stare",
            "estimare",
            "moneda",
        ]
    )

    def number(n):
        return f"{n // 100},{n % 100:02}"

    for r in filtered(request, rows_for(request.user, clock.today())):
        out.writerow(
            [
                r.customer.code,
                r.customer.name,
                str(r.invoice),
                r.invoice.due,
                number(r.invoice.total),
                number(r.balance),
                r.label,
                number(r.estimate),
                "RON",
            ]
        )
    return response


class TeamForm(UserCreationForm):
    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "manager"]
        labels = {"manager": "Administrator"}


@manager
def team(request):
    users = User.objects.filter(company=request.user.company)
    form = TeamForm(request.POST or None)
    if request.method == "POST":
        if "toggle" in request.POST:
            value = request.POST["toggle"]
            if not value.isdecimal() or len(value) > 18:
                raise Http404
            person = get_object_or_404(users.exclude(pk=request.user.id), pk=int(value))
            person.is_active = not person.is_active
            person.save(update_fields=["is_active"])
            return redirect("team")
        if form.is_valid():
            person = form.save(commit=False)
            person.company = request.user.company
            person.save()
            messages.success(request, "Contul a fost creat.")
            return redirect("team")
    return render(request, "team.html", {"users": users, "form": form})
