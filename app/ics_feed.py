"""Flux iCalendar (RFC 5545) des sorties des éditions suivies : un événement « journée » par tome."""
from datetime import date, timedelta

from . import timeutil


def _escape(text):
    return str(text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    """Lignes de 75 octets maximum, suite préfixée d'une espace (RFC 5545 §3.1)."""
    data, parts = line.encode("utf-8"), []
    while len(data) > 75:
        cut = 75
        while (data[cut] & 0xC0) == 0x80:  # ne pas couper un caractère UTF-8
            cut -= 1
        parts.append(data[:cut].decode("utf-8"))
        data = b" " + data[cut:]
    parts.append(data.decode("utf-8"))
    return "\r\n".join(parts)


def ics(volumes):
    stamp = timeutil.now().strftime("%Y%m%dT%H%M%S")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MangaCollec Addon//Sorties//FR",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:Sorties mangas", "X-WR-TIMEZONE:Europe/Paris"]
    for volume in sorted(volumes, key=lambda v: v["release_date"] or ""):
        if not volume.get("release_date"):
            continue
        day = date.fromisoformat(volume["release_date"])
        title = f'{volume["series"]} t.{volume["number"]}'
        if volume["edition"] != "Édition simple":
            title += f' ({volume["edition"]})'
        details = [f'Éditeur : {volume["publisher"]}', f'Prix estimé : {volume["price_new"]:.2f} €']
        if volume.get("isbn"):
            details.append(f'ISBN : {volume["isbn"]}')
        lines += ["BEGIN:VEVENT", f'UID:{volume["id"]}@mangacollec-addon', f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_escape('📚 ' + title)}", f"DESCRIPTION:{_escape(chr(10).join(details))}",
                  "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
