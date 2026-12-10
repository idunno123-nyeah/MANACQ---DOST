import csv
import hashlib
import io
from datetime import datetime, timedelta
from django.db import transaction
from django.utils import timezone

from dss.models import CsvImportBatch, Product, SalesTransaction, StockMovement

MAX_REALISTIC_CSV_QTY = 500


def import_sales_csv_file(uploaded_file, user):
    """
    Parses a CSV file with columns `date,sku,quantity`, blocks accidental duplicate
    re-uploads via SHA-256 content hash, validates matching SKUs, freezes unit_cost
    and unit_price at sale time, and deducts inventory with StockMovement audit logs.
    """
    raw_bytes = uploaded_file.read()
    file_hash = hashlib.sha256(raw_bytes).hexdigest()

    if CsvImportBatch.objects.filter(file_hash=file_hash, rows_imported__gt=0).exists():
        return {
            "batch": None,
            "imported": 0,
            "skipped": 0,
            "duplicate": True,
            "errors": ["This exact CSV file was already uploaded earlier. Duplicate upload blocked to prevent double-counting."],
        }

    raw_text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.reader(io.StringIO(raw_text))
    products_by_sku = {p.sku.upper(): p for p in Product.objects.filter(is_active=True)}

    imported = 0
    skipped = 0
    errors = []

    with transaction.atomic():
        batch = CsvImportBatch.objects.create(
            filename=getattr(uploaded_file, "name", "uploaded_sales.csv"),
            file_hash=file_hash,
            uploaded_by=user,
        )

        for row_num, row in enumerate(reader, start=1):
            if not row or all(not c.strip() for c in row):
                continue
            if row_num == 1 and any("sku" in c.lower() for c in row):
                continue
            if len(row) < 3:
                skipped += 1
                errors.append(f"Row {row_num}: expected 3 columns (date,sku,quantity).")
                continue

            date_str, sku_str, qty_str = row[0].strip(), row[1].strip().upper(), row[2].strip()
            today = timezone.localdate()
            try:
                sale_date = datetime.strptime(date_str, "%Y-%m-%d").date()
                if sale_date > today:
                    raise ValueError("Future date is not allowed")
                if sale_date < today - timedelta(days=1095):
                    raise ValueError("Date is over 3 years old")
                qty = int(qty_str)
                if qty <= 0:
                    raise ValueError("Quantity must be positive")
                if qty > MAX_REALISTIC_CSV_QTY:
                    raise ValueError(f"Quantity exceeds realistic single-day limit ({MAX_REALISTIC_CSV_QTY})")
            except ValueError as exc:
                skipped += 1
                errors.append(f"Row {row_num}: invalid date/quantity ({exc}).")
                continue

            product = products_by_sku.get(sku_str)
            if not product:
                skipped += 1
                errors.append(f"Row {row_num}: unknown SKU '{sku_str}'.")
                continue

            SalesTransaction.objects.create(
                product=product,
                sale_date=sale_date,
                quantity_sold=qty,
                unit_cost=product.unit_cost,
                unit_price=product.selling_price,
                source=SalesTransaction.SOURCE_CSV,
                csv_batch=batch,
                recorded_by=user,
            )

            product.current_stock = max(0, product.current_stock - qty)
            product.save(update_fields=["current_stock", "updated_at"])

            StockMovement.objects.create(
                product=product,
                movement_type=StockMovement.TYPE_SALE,
                quantity_delta=-qty,
                balance_after=product.current_stock,
                reference_note=f"CSV Import: {batch.filename}",
                created_by=user,
            )
            imported += 1

        batch.rows_imported = imported
        batch.rows_skipped = skipped
        batch.save(update_fields=["rows_imported", "rows_skipped"])

    return {"batch": batch, "imported": imported, "skipped": skipped, "duplicate": False, "errors": errors[:5]}
