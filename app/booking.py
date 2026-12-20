"""Aus einem Anycubic-Cloud-Druck eine Spulwerk-Buchung machen.

Reine Rechenlogik ohne Netz und Datenbank, damit sie sich leicht testen laesst.

Regeln:
  * Erledigt (Status 2): volle Gramm aus dem Slicer.
  * Abgebrochen (Status 3): Anteil = tatsaechlich verbrauchte Laenge
    (supplies_usage, in mm) / geplante Laenge (used_filament, in m).
    Fehlt die Laenge, zaehlt der Fortschritt in Prozent.
  * Kobra 3 V2: alles von der Spule im Slot "Kobra 3 V2" (Index 4).
  * Kobra X: Die Cloud speichert nicht, welche Datei-Farbe in welchen ACE-Slot
    ging. Vorschlag: gleiches Material, naechste Farbe unter den Farben, die
    die ACE beim Druck gemeldet hat. Der Druck wird als "geschaetzt" markiert
    und laesst sich in der Oberflaeche korrigieren.
"""

import json
import math
from datetime import datetime

DONE, CANCELLED = 2, 3
KOBRA3_SLOT = 4
SLOT_NAMES = ["Kobra X · 1", "Kobra X · 2", "Kobra X · 3", "Kobra X · 4", "Kobra 3 V2"]


def parse(v):
    if isinstance(v, str) and v[:1] in "{[":
        try:
            return json.loads(v)
        except ValueError:
            return {}
    return v if v is not None else {}


def family(material):
    """'PLA Silk' -> 'PLA', 'PETG-HF' -> 'PETG'."""
    m = str(material or "").upper().replace("+", " ").replace("-", " ").split()
    return m[0] if m else ""


def to_hex(rgb):
    try:
        r, g, b = (max(0, min(255, int(x))) for x in list(rgb)[:3])
        return f"#{r:02x}{g:02x}{b:02x}"
    except (TypeError, ValueError):
        return ""


def from_hex(h):
    h = str(h or "").lstrip("#")
    if len(h) != 6:
        return None
    try:
        return [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        return None


def lab(rgb):
    """sRGB (0-255) -> CIE Lab, damit Farbabstaende dem Auge entsprechen."""
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(float(x)) for x in list(rgb)[:3])
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = [t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116 for t in (x, y, z)]
    return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])


def dist(a, b):
    try:
        return math.dist(lab(a), lab(b))
    except (TypeError, ValueError):
        return 1e9


def factor(project):
    status = project.get("print_status")
    if status == DONE:
        return 1.0
    settings = parse(project.get("settings"))
    result = parse(project.get("slice_result"))
    used_mm = settings.get("supplies_usage") if isinstance(settings, dict) else None
    planned_m = result.get("used_filament") if isinstance(result, dict) else None
    try:
        if used_mm is not None and planned_m:
            return max(0.0, min(1.0, float(used_mm) / (float(planned_m) * 1000)))
    except (TypeError, ValueError):
        pass
    try:
        return max(0.0, min(1.0, float(project.get("progress") or 0) / 100))
    except (TypeError, ValueError):
        return 0.0


def is_kobra3(project):
    name = str(project.get("printer_name") or project.get("machine_name") or "").lower()
    return "kobra 3" in name


def guess_slot(paint, ace_slots):
    """Bester ACE-Slot (0-3) fuer eine Datei-Farbe, oder None."""
    fam = family(paint.get("material_type"))
    best, best_d = None, 1e9
    for s in ace_slots or []:
        idx = s.get("index")
        if idx is None or not s.get("type"):
            continue
        d = dist(paint.get("paint_color"), s.get("color"))
        if fam and family(s.get("type")) != fam:
            d += 1000
        if d < best_d:
            best, best_d = int(idx), d
    if best is None:
        idx = paint.get("paint_index")
        return int(idx) if isinstance(idx, int) and 0 <= idx < 4 else None
    return best


def spool_name(s):
    return " ".join(x for x in (s.get("brand"), s.get("material"), s.get("color")) if x).strip() or "Spule"


def book(project, slots, spools, ace_slots):
    """Liefert (druck_dokument, {spulen_id: gramm}) oder None, wenn nichts zu buchen ist."""
    status = project.get("print_status")
    if status not in (DONE, CANCELLED):
        return None
    sp = parse(project.get("slice_param"))
    paints = (sp.get("paint_infos") if isinstance(sp, dict) else None) or []
    f = factor(project)
    kobra3 = is_kobra3(project)

    uses, deltas, cost, guessed, missing, warn = [], {}, 0.0, False, False, []
    for p in paints:
        grams = round(float(p.get("filament_used") or 0) * f, 1)
        if grams <= 0:
            continue
        if kobra3:
            slot = KOBRA3_SLOT
        else:
            slot = guess_slot(p, ace_slots)
            guessed = guessed or len([x for x in paints if float(x.get("filament_used") or 0) > 0]) > 1
        sid = slots[slot] if slot is not None and slot < len(slots) else ""
        spool = spools.get(sid) if sid else None
        if spool:
            label, color = spool_name(spool), spool.get("hex") or to_hex(p.get("paint_color"))
            deltas[sid] = deltas.get(sid, 0) + grams
            total = float(spool.get("total") or 0)
            if total and spool.get("price") not in ("", None):
                cost += float(spool["price"]) / total * grams
            if family(spool.get("material")) and family(p.get("material_type")) and \
                    family(spool.get("material")) != family(p.get("material_type")):
                warn.append(f"Material passt nicht: Datei {p.get('material_type')}, Spule {spool.get('material')}")
        else:
            missing = True
            where = SLOT_NAMES[slot] if slot is not None else "unbekannter Slot"
            label, color = f"{where}: keine Spule zugeordnet", to_hex(p.get("paint_color"))
        uses.append({"sid": sid if spool else "", "g": grams, "label": label, "hex": color,
                     "slot": slot, "paint": p.get("paint_index"), "fileHex": to_hex(p.get("paint_color")),
                     "fileMat": p.get("material_type") or ""})

    ts = project.get("start_time") or project.get("create_time") or 0
    try:
        day = datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError):
        day = datetime.now().strftime("%Y-%m-%d")
    notes = []
    if status == CANCELLED:
        notes.append(f"abgebrochen, {round(f * 100)} % verbraucht")
    if guessed:
        notes.append("Slot-Zuordnung geschätzt")
    notes += warn
    doc = {
        "id": "ac" + str(project.get("id")),
        "acId": str(project.get("id")),
        "name": str(project.get("gcode_name") or "Anycubic-Druck"),
        "printer": "Kobra 3 V2" if kobra3 else "Kobra X",
        "date": day,
        "min": int(project.get("print_time") or 0),
        "uses": uses,
        "cost": round(cost, 2),
        "notes": " · ".join(notes) or "Anycubic Cloud",
        "status": "abgebrochen" if status == CANCELLED else "erledigt",
        "check": bool(guessed or missing or warn),
        "t": int(datetime.now().timestamp() * 1000),
    }
    return doc, deltas


def need(project, ace_slots):
    """Restbedarf eines laufenden Drucks: [{"slot", "g", "fileHex"}], g = noch fehlende Gramm."""
    sp = parse(project.get("slice_param"))
    paints = (sp.get("paint_infos") if isinstance(sp, dict) else None) or []
    try:
        left = 1 - max(0.0, min(100.0, float(project.get("progress") or 0))) / 100
    except (TypeError, ValueError):
        left = 1.0
    kobra3 = is_kobra3(project)
    out = {}
    for p in paints:
        grams = float(p.get("filament_used") or 0) * left
        if grams <= 0:
            continue
        slot = KOBRA3_SLOT if kobra3 else guess_slot(p, ace_slots)
        if slot is None:
            continue
        e = out.setdefault(slot, {"slot": slot, "g": 0.0, "fileHex": to_hex(p.get("paint_color"))})
        e["g"] += grams
    return [dict(e, g=round(e["g"])) for e in out.values()]


def shortages(needs, slots, spools):
    """Slots, deren Spule fuer den Restbedarf nicht reicht."""
    out = []
    for n in needs:
        sid = slots[n["slot"]] if n["slot"] < len(slots) else ""
        sp = spools.get(sid) if sid else None
        if sp is not None and float(sp.get("rest") or 0) < n["g"]:
            out.append({"slot": n["slot"], "need": n["g"], "rest": round(float(sp.get("rest") or 0)),
                        "name": spool_name(sp)})
    return out
