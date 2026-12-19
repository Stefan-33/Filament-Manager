"""Test 2: Filamente im Slicer, ACE-Slots und Slot-Zuordnung pro Druck.

Nur lesen, nichts aendern. Zeigt:
  1. Deine eigenen Filament-Profile aus Anycubic Slicer Next ("Mein Filament").
  2. Was laut Cloud gerade in den Druckern bzw. ACE-Slots steckt.
  3. Fuer die neuesten Kobra-X-Drucke alle Felder zu Slot/Farbe/Zuordnung.
Rohdaten landen nur lokal in anycubic_details.json (neben diesem Skript).
"""

import glob
import json
import os
import re

from anycubic_test import HERE, STATUS, login, run

WIDE = re.compile(r"slot|ams|box|paint|map|index|colou?r|rgb|material|filament|suppl|used|spool|tray|weight", re.I)


def show(obj, limit=80, pattern=WIDE):
    n = 0
    for path, val in walk_any(obj, pattern):
        print(f"  {path} = {str(val)[:90]}")
        n += 1
        if n >= limit:
            print("  ... (gekuerzt)")
            return
    if n == 0:
        print("  (keine passenden Felder)")


def walk_any(obj, pattern, path=""):
    """Wie walk(), aber mit eigenem Muster und auch fuer Werte in Listen."""
    if isinstance(obj, str) and obj[:1] in "{[":
        try:
            obj = json.loads(obj)
        except ValueError:
            pass
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if pattern.search(k) and not isinstance(v, (dict, list)):
                yield p, v
            yield from walk_any(v, pattern, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:16]):
            yield from walk_any(v, pattern, f"{path}[{i}]")


def slicer_filaments():
    base = os.path.join(os.environ.get("APPDATA", ""), "AnycubicSlicerNext", "user")
    files = sorted(glob.glob(os.path.join(base, "**", "filament", "*.json"), recursive=True))
    print(f"=== 1) Eigene Filament-Profile im Slicer ({len(files)}) ===")
    out = []
    for f in files:
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        first = lambda k: (d.get(k) or [""])[0] if isinstance(d.get(k), list) else (d.get(k) or "")  # noqa: E731
        row = {
            "name": d.get("name") or os.path.splitext(os.path.basename(f))[0],
            "typ": first("filament_type"),
            "marke": first("filament_vendor"),
            "farbe": first("default_filament_colour") or first("filament_colour"),
            "basis": d.get("inherits", ""),
        }
        out.append(row)
        print(f"  {row['name']} | {row['typ']} | {row['marke']} | {row['farbe']} | basiert auf: {row['basis']}")
    if not files:
        print(f"  keine gefunden unter {base}")
    return out


async def main():
    import aiohttp

    result = {"slicer_filamente": slicer_filaments()}

    jar = aiohttp.CookieJar()
    async with aiohttp.ClientSession(cookie_jar=jar) as session:
        api = await login(session, jar)
        if api is None:
            return

        print("=== 2) Drucker und ACE-Slots laut Cloud ===")
        printers = await api.list_my_printers(raw_data=True)
        result["drucker"] = []
        for pr in (printers or {}).get("data") or []:
            pid = pr.get("id")
            print(f"\n-- {pr.get('name')} ({pr.get('machine_type') or pr.get('model')}) --")
            try:
                info = await api.printer_info_for_id(pid, raw_data=True)
            except Exception as exc:  # noqa: BLE001
                print(f"  Info nicht abrufbar ({type(exc).__name__})")
                info = None
            result["drucker"].append({"liste": pr, "info": info})
            show(info or pr, limit=60)

        print("\n=== 3) Slot-Zuordnung der neuesten Kobra-X-Drucke ===")
        resp = await api.list_all_projects(page=1, raw_data=True)
        projects = [p for p in (resp or {}).get("data") or []
                    if "kobra x" in str(p.get("printer_name") or p.get("machine_name")).lower()]
        result["projekte"] = []
        for p in projects[:2]:
            print(f"\n-- {p.get('gcode_name')} | {STATUS.get(p.get('print_status'), p.get('print_status'))} --")
            sp = p.get("slice_param")
            if isinstance(sp, str):
                try:
                    sp = json.loads(sp)
                except ValueError:
                    pass
            if isinstance(sp, dict):
                for i, pi in enumerate(sp.get("paint_infos") or []):
                    print(f"  paint_infos[{i}] komplett: {json.dumps(pi, ensure_ascii=False)[:200]}")
            print("  Felder aus der Liste:")
            show(p, limit=50)
            try:
                extra = await api.project_info_for_id(p.get("id"))
            except Exception as exc:  # noqa: BLE001
                print(f"  Projekt-Info nicht abrufbar ({type(exc).__name__})")
                extra = None
            if extra is not None:
                print("  Felder aus Projekt-Info:")
                print("  Hauptfelder:", ", ".join(sorted(extra.keys())) if isinstance(extra, dict) else type(extra))
                show(extra, limit=60)
            result["projekte"].append({"liste": p, "info": extra})

    with open(os.path.join(HERE, "anycubic_details.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2, default=str)
    print("\nFertig. Rohdaten liegen in anycubic_details.json (nur auf diesem PC).")


if __name__ == "__main__":
    run(main())
