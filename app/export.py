"""تصدير Excel (xlsx) للسطور الجاهزة من الخدمات."""

from decimal import Decimal


def write_sheet(path, headers, rows, title="", totals=None):
    """بيكتب ملف xlsx ويرجع المسار. محتاج openpyxl."""
    from app import trial
    if trial.is_trial():
        from app.errors import BusinessError
        raise BusinessError("التصدير مش متاح في النسخة التجريبية.")
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    wb = Workbook()
    ws = wb.active
    ws.title = (title or "بيانات")[:28]
    ws.sheet_view.rightToLeft = True
    if title:
        ws.append([title])
        ws["A1"].font = Font(bold=True, size=13)
        ws["A1"].alignment = Alignment(horizontal="center")
    ws.append(list(headers))
    header_row = ws.max_row
    for cell in ws[header_row]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
    for row in rows:
        out = []
        for v in row:
            out.append(float(v) if isinstance(v, Decimal) else v)
        ws.append(out)
    if totals:
        ws.append(list(totals))
        for cell in ws[ws.max_row]:
            cell.font = Font(bold=True)
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[ws.cell(row=header_row, column=col).column_letter].width = 16
    wb.save(path)
    return path
