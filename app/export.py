"""Resumen mensual de facturas en Excel."""
from __future__ import annotations

from pathlib import Path

from .db import Invoice


def export_month(invoices: list[Invoice], target: Path, mes: str) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = f"Facturas {mes}"
    navy = PatternFill("solid", fgColor="0F172A")
    thin = Side(style="thin", color="E2E8F0")

    ws["A1"] = f"Resumen de facturas de combustible — {mes}"
    ws["A1"].font = Font(size=14, bold=True, color="0F172A")
    ws.merge_cells("A1:J1")

    headers = ["Fecha", "Emisor", "RFC emisor", "Serie/Folio", "UUID", "Subtotal", "IVA", "Total",
               "XML", "PDF"]
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=3, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = navy
        c.alignment = Alignment(horizontal="center", vertical="center")

    row = 4
    for inv in sorted(invoices, key=lambda i: i.fecha):
        vals = [inv.fecha[:10], inv.nombre_emisor, inv.rfc_emisor, f"{inv.serie}{inv.folio}", inv.uuid,
                inv.subtotal, inv.iva, inv.total,
                Path(inv.xml_path).name if inv.xml_path else "", Path(inv.pdf_path).name if inv.pdf_path else "—"]
        for col, v in enumerate(vals, 1):
            c = ws.cell(row=row, column=col, value=v)
            c.border = Border(bottom=thin)
            if col in (6, 7, 8):
                c.number_format = '"$"#,##0.00'
        row += 1

    if invoices:
        ws.cell(row=row, column=5, value="TOTAL").font = Font(bold=True)
        for col in (6, 7, 8):
            letter = get_column_letter(col)
            c = ws.cell(row=row, column=col, value=f"=SUM({letter}4:{letter}{row - 1})")
            c.font = Font(bold=True)
            c.number_format = '"$"#,##0.00'

    widths = [12, 38, 16, 14, 38, 14, 12, 14, 40, 40]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A4"
    wb.save(target)
    return target
