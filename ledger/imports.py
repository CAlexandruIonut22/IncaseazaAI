import csv
import hashlib
import io
import re
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from defusedxml.ElementTree import iterparse
from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook

from . import clock
from .models import Activity, Company, Customer, Invoice, Upload

FIELDS = ["cod", "client", "serie", "numar", "emitere", "scadenta", "total", "moneda"]
LIMIT = 5000


def amount(text, strict=False):
    if not re.fullmatch(
        r"\d{1,12}" + (r"[.,]\d{2}" if strict else r"(?:[.,]\d{1,2})?"), text
    ):
        raise ValueError("Suma trebuie să aibă două zecimale, fără separatori de mii.")
    value = int(Decimal(text.replace(",", ".")) * 100)
    if value <= 0:
        raise ValueError("Suma trebuie să fie pozitivă.")
    return value


def as_date(text):
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError("Folosește o dată validă în format AAAA-LL-ZZ sau ZZ.LL.AAAA.")


def excel_rows(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = archive.infolist()
        names = {f.filename for f in files}
        if (
            len(files) > 200
            or len(files) != len(names)
            or sum(f.file_size for f in files) > 25 * 1024**2
            or not {"xl/workbook.xml", "[Content_Types].xml"} <= names
        ):
            raise ValueError(
                "Structură XLSX invalidă sau peste 25 MB după decomprimare."
            )
        sheets = [n for n in names if re.fullmatch(r"xl/worksheets/[^/]+\.xml", n)]
        if len(sheets) != 1 or any(
            "vbaProject" in n or "externalLinks/" in n for n in names
        ):
            raise ValueError(
                "Alege un registru cu o singură foaie, fără macrocomenzi sau legături externe."
            )
        count = cells = 0
        with archive.open(sheets[0]) as src:
            for _, element in iterparse(src):
                tag = element.tag.rsplit("}", 1)[-1]
                if tag == "f":
                    raise ValueError(f"Rândul {count + 1} conține o formulă.")
                if tag == "c":
                    cells += 1
                    coord = element.get("r", "")
                    if cells > 48 or (
                        coord and not re.fullmatch(r"(?:[A-Z]|A[A-V])[0-9]+", coord)
                    ):
                        raise ValueError(f"Rândul {count + 1} are peste 48 de coloane.")
                if tag == "row":
                    cells = 0
                    count += 1
                    if max(count, int(element.get("r", "0"))) > LIMIT + 1:
                        raise ValueError("Limita este de 5.000 de rânduri.")
                element.clear()
    book = load_workbook(
        io.BytesIO(data), read_only=True, data_only=False, keep_links=False
    )
    try:
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        for row in sheet.iter_rows(values_only=True):

            def cell(v):
                if isinstance(v, datetime):
                    return v.date().isoformat()
                if isinstance(v, (float, int)) and not isinstance(v, bool):
                    n = Decimal(str(v))
                    if n.as_tuple().exponent < -2:
                        return str(n)
                    return v
                return "" if v is None else str(v)

            yield [cell(v) for v in row]
    finally:
        book.close()


def read_file(filename, data):
    if len(data) > 5 * 1024**2:
        raise ValueError("Fișierul depășește limita de 5 MB.")
    ext = Path(filename).suffix.lower()
    try:
        if ext == ".csv":
            stream = io.StringIO(data.decode("utf-8-sig"), newline="")
            source = csv.reader(stream, delimiter=";", strict=True)
        elif ext == ".xlsx":
            source = excel_rows(data)
        else:
            raise ValueError("Alege un fișier CSV sau XLSX.")
        rows = []
        for i, row in enumerate(source, 1):
            if i > LIMIT + 1:
                raise ValueError("Limita este de 5.000 de rânduri.")
            row = [v.strip() if isinstance(v, str) else v for v in row]
            if len(row) > 48 or any(len(str(v)) > 256 or "\0" in str(v) for v in row):
                raise ValueError(
                    f"Rândul {i} depășește limitele pentru coloane sau text."
                )
            if any(str(v).startswith(("=", "+", "-", "@")) for v in row):
                raise ValueError(f"Rândul {i} conține o formulă sau o valoare cu semn.")
            if any(row):
                rows.append([i, row])
    except UnicodeError:
        raise ValueError("Salvează fișierul CSV în UTF-8.")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Fișier deteriorat sau structură incompatibilă.") from exc
    if len(rows) < 2 or len(rows[0][1]) < 8:
        raise ValueError(
            "Sunt necesare opt coloane și cel puțin o factură. Separatorul CSV este punct și virgulă."
        )
    return rows


def stage(user, name, data):
    Upload.objects.filter(
        saved=False, created__lt=timezone.now() - timedelta(hours=1)
    ).delete()
    rows = read_file(name, data)
    headers = [str(x).lower() for x in rows[0][1]]
    matched = {key: headers.index(key) for key in FIELDS if key in headers}
    available = iter(i for i in range(len(headers)) if i not in matched.values())
    mapping = {
        key: matched[key] if key in matched else next(available) for key in FIELDS
    }
    return Upload.objects.create(
        company=user.company,
        author=user,
        rows=rows,
        mapping=mapping,
        digest=hashlib.sha256(data).hexdigest(),
        created=timezone.now(),
    )


@transaction.atomic
def inspect_upload(user, pk, mapping=None, save=False, when=None):
    company = Company.objects.select_for_update().get(pk=user.company_id)
    batch = Upload.objects.select_for_update().get(company=company, author=user, pk=pk)
    if batch.saved:
        return batch
    mapping = batch.mapping if mapping is None else mapping
    if (
        set(mapping) != set(FIELDS)
        or len(set(mapping.values())) != 8
        or any(index not in range(len(batch.rows[0][1])) for index in mapping.values())
    ):
        raise ValueError("Alege câte o coloană diferită pentru fiecare câmp.")
    batch.mapping = mapping
    clients = dict(Customer.objects.filter(company=company).values_list("code", "name"))
    existing = {
        (i.series, i.number): (i.customer.code, i.issued, i.due, i.total)
        for i in Invoice.objects.filter(company=company).select_related("customer")
    }
    results, new = [], []
    for line, row in batch.rows[1:]:
        status, reason = "nouă", ""
        try:
            if len(row) != len(batch.rows[0][1]):
                raise ValueError("Numărul de coloane diferă de antet.")
            code, name, series, num, issued, due, total, currency = [
                str(row[mapping[k]]) for k in FIELDS
            ]
            if not all([code, name, series, num]) or any(
                len(v) > limit
                for v, limit in zip([code, name, series, num], [48, 120, 32, 40])
            ):
                raise ValueError(
                    "Completează codul, clientul, seria și numărul în limitele permise."
                )
            if currency != "RON":
                raise ValueError("Sunt acceptate doar facturi în RON.")
            issued, due = as_date(issued), as_date(due)
            if due < issued:
                raise ValueError("Scadența precedă emiterea.")
            value = amount(total, strict=isinstance(row[mapping["total"]], str))
            key, values = (series, num), (code, issued, due, value)
            if code in clients and clients[code] != name:
                status, reason = (
                    "conflict",
                    "Codul clientului corespunde altei denumiri.",
                )
            elif key in existing:
                if existing[key] != values:
                    status, reason = (
                        "conflict",
                        f"Factura {series}-{num} există cu alte date.",
                    )
                else:
                    status = "duplicat"
            else:
                existing[key], clients[code] = values, name
                new.append((key, values))
        except ValueError as exc:
            status, reason = "eroare", str(exc)
        results.append({"line": line, "status": status, "reason": reason})
    batch.results = results
    if save and not any(r["reason"] for r in results):
        for (series, num), (code, issued, due, total) in new:
            client, _ = Customer.objects.get_or_create(
                company=company, code=code, defaults={"name": clients[code]}
            )
            invoice = Invoice.objects.create(
                company=company,
                customer=client,
                series=series,
                number=num,
                issued=issued,
                due=due,
                total=total,
            )
            Activity.objects.create(
                invoice=invoice,
                customer=client,
                author=user,
                when=when or clock.now(),
                kind="Factură importată",
                note=f"Import #{batch.pk}",
                version=1,
            )
        batch.saved = True
        batch.rows = []
    batch.save()
    return batch
