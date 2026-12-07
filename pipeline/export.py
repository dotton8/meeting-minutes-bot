"""Export a meeting's action items as an iCalendar (.ics) file (RFC 5545).

Each action item with a due date becomes an all-day event on that date, so the file can be
opened in Outlook, Google Calendar or Apple Calendar. Items without a due date are skipped.
"""
from datetime import date, datetime, timedelta, timezone


def _escape(text: str) -> str:
    """Escape TEXT values per RFC 5545 section 3.3.11."""
    return (str(text or "").replace("\\", "\\\\").replace(";", "\\;")
            .replace(",", "\\,").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """Fold lines longer than 75 octets (RFC 5545 section 3.1)."""
    out, raw = [], line.encode("utf-8")
    while len(raw) > 75:
        cut = 75
        while (raw[cut] & 0xC0) == 0x80:  # don't split a UTF-8 character
            cut -= 1
        out.append(raw[:cut].decode("utf-8"))
        raw = b" " + raw[cut:]
    out.append(raw.decode("utf-8"))
    return "\r\n".join(out)


def action_items_to_ics(meeting_id: str, meeting_date: str, items: list) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Meeting Minutes Bot//CS 345//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for i, item in enumerate(items):
        if not item.get("due_date"):
            continue
        due = date.fromisoformat(item["due_date"])
        lines += [
            "BEGIN:VEVENT",
            f"UID:{meeting_id}-{i}@meeting-minutes-bot",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{due:%Y%m%d}",
            f"DTEND;VALUE=DATE:{due + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escape(item['task'])} ({_escape(item['owner'])})",
            f"DESCRIPTION:{_escape('Action item from the meeting on ' + meeting_date)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
