"""Exports Excel (.xlsx) et envoi par e-mail."""
import io
import re
import smtplib
from email.message import EmailMessage

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import config, connectors

HEADER_FILL = PatternFill("solid", fgColor="2B2D42")
HEADER_FONT = Font(bold=True, color="FFFFFF")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_FORMULA_START = ("=", "+", "-", "@")


def _safe(value):
    """Neutralise l'injection de formules (texte venant de sites tiers)."""
    if isinstance(value, str) and value.startswith(_FORMULA_START):
        return "'" + value
    return value


def add_sheet(workbook, title, columns, rows):
    sheet = workbook.create_sheet(re.sub(r"[\[\]\*\?/\\:]", " ", title)[:31] or "Feuille")
    sheet.append([c["label"] for c in columns])
    for cell in sheet[1]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center")
    for row in rows:
        values = [row.get(c["key"]) for c in columns] if isinstance(row, dict) else list(row)[:len(columns)]
        sheet.append([_safe(v) for v in values])
    for index, column in enumerate(columns, start=1):
        letter = get_column_letter(index)
        if column.get("type") == "money":
            for cell in sheet[letter][1:]:
                cell.number_format = '#,##0.00 "€"'
        width = max([len(str(column["label"]))] + [len(str(c.value or "")) for c in sheet[letter][1:200]])
        sheet.column_dimensions[letter].width = min(max(10, width + 2), 60)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    return sheet


def workbook_bytes(sheets):
    """sheets = [(titre, colonnes, lignes)] ; colonnes = [{key, label, type?}]."""
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, columns, rows in sheets:
        add_sheet(workbook, title, columns, rows)
    if not workbook.sheetnames:
        workbook.create_sheet("Vide")
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def mail_enabled():
    return bool(config.SMTP_HOST and config.SMTP_FROM)


def send_mail(recipients, subject, body, filename, content, sender=None, mimetype=XLSX):
    if not mail_enabled():
        raise RuntimeError("SMTP non configuré (SMTP_HOST, SMTP_FROM).")
    if not connectors.is_enabled("smtp"):
        raise RuntimeError("Connecteur e-mail désactivé (Réglages → Sources et connecteurs).")
    message = EmailMessage()
    message["From"] = config.SMTP_FROM
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject
    message.set_content(body)
    maintype, subtype = mimetype.split("/")
    message.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)
    factory = sender or smtplib.SMTP
    with factory(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as smtp:
        if config.SMTP_STARTTLS:
            smtp.starttls()
        if config.SMTP_USER:
            smtp.login(config.SMTP_USER, config.SMTP_PASSWORD)
        smtp.send_message(message)
