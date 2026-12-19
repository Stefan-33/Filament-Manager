"""Anycubic-Druckhistorie – Testskript fuer den Filament-Manager.

Was es tut (nur lesen, nichts aendern):
  1. Sucht die Anmeldung (Token) von Anycubic Slicer Next auf diesem PC
     (%APPDATA%\\AnycubicSlicerNext\\log\\debug_*.log und AnycubicSlicerNext.conf).
  2. Fragt damit die Druckhistorie aus der Anycubic-Cloud ab.
  3. Zeigt die letzten Drucke und alle Felder, die nach Slot/Material/Gewicht aussehen.
  4. Speichert die Rohdaten nur lokal in anycubic_historie.json (neben diesem Skript).

Der Token wird nur an Anycubic geschickt und nie angezeigt.
Nutzt die Bibliothek anycubic-cloud-api (GPL-3.0, inoffiziell).
"""

import asyncio
import base64
import glob
import json
import os
import re
import sys
import time
from datetime import datetime

JWT_RE = re.compile(rb"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}")
INTERESTING = re.compile(r"slot|ams|box|material|weight|filament|suppl|colou?r|consum|used|tray", re.I)
STATUS = {1: "druckt", 2: "Erledigt", 3: "Abgebrochen", 4: "Download", 5: "Pruefung",
          6: "Vorheizen", 7: "Slicen", 9: "Leveln"}
HERE = os.path.dirname(os.path.abspath(__file__))


def jwt_exp(token: bytes):
    """Ablaufzeit (Unix-Sekunden) aus dem Token lesen, None wenn unlesbar."""
    try:
        payload = token.split(b".")[1]
        payload += b"=" * (-len(payload) % 4)
        return int(json.loads(base64.urlsafe_b64decode(payload)).get("exp", 0)) or None
    except Exception:
        return None


def find_tokens():
    """Alle noch gueltigen Tokens, neuester zuerst."""
    appdata = os.environ.get("APPDATA", "")
    base = os.path.join(appdata, "AnycubicSlicerNext")
    files = glob.glob(os.path.join(base, "log", "debug_*.log")) + [os.path.join(base, "AnycubicSlicerNext.conf")]
    found = {}
    for path in files:
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        for m in JWT_RE.finditer(data):
            tok = m.group(0)
            exp = jwt_exp(tok)
            if exp and exp > time.time():
                found[tok] = max(exp, found.get(tok, 0))
    print(f"Gesucht in {len(files)} Dateien unter {base}")
    return [t.decode() for t, _ in sorted(found.items(), key=lambda kv: -kv[1])]


def walk(obj, path=""):
    """Alle Felder liefern, deren Name nach Slot/Material/Gewicht klingt."""
    if isinstance(obj, str) and obj[:1] in "{[":
        try:
            obj = json.loads(obj)
        except ValueError:
            pass
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else k
            if INTERESTING.search(k) and not isinstance(v, (dict, list)):
                yield p, v
            yield from walk(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:12]):
            yield from walk(v, f"{path}[{i}]")


def ts(v):
    try:
        v = int(v)
        return datetime.fromtimestamp(v / 1000 if v > 1e11 else v).strftime("%d.%m. %H:%M")
    except (TypeError, ValueError, OSError):
        return "?"


async def login(session, jar):
    """Mit dem Slicer-Token anmelden. Liefert die API oder None."""
    from anycubic_cloud_api import AnycubicAPI, AnycubicAuthMode
    tokens = find_tokens()
    if not tokens:
        print("\nKein gueltiger Token gefunden.")
        print("-> Anycubic Slicer Next starten, einloggen, Drucker muss sichtbar sein. Dann nochmal starten.")
        return None
    print(f"{len(tokens)} gueltige(r) Token gefunden, probiere ...")
    for tok in tokens[:5]:
        cand = AnycubicAPI(session=session, cookie_jar=jar)
        cand.set_authentication(auth_token=tok, auth_mode=AnycubicAuthMode.SLICER)
        try:
            if await cand.check_api_tokens():
                print("Anmeldung bei der Anycubic-Cloud: OK\n")
                return cand
        except Exception as exc:  # noqa: BLE001
            print(f"  Token abgelehnt ({type(exc).__name__})")
    print("\nDie Cloud hat keinen Token angenommen.")
    print("-> Im Slicer ab- und wieder anmelden, dann nochmal starten.")
    return None


def run(coro):
    """asyncio starten, unter Windows mit Selector-Loop (ohne Deprecation-Warnung)."""
    if sys.platform == "win32":
        return asyncio.run(coro, loop_factory=asyncio.SelectorEventLoop)
    return asyncio.run(coro)


async def main():
    try:
        import aiohttp
        import anycubic_cloud_api  # noqa: F401
    except ImportError:
        print("Bibliothek fehlt. Bitte anycubic_test.bat starten (installiert sie automatisch).")
        return

    jar = aiohttp.CookieJar()
    async with aiohttp.ClientSession(cookie_jar=jar) as session:
        api = await login(session, jar)
        if api is None:
            return
        resp = await api.list_all_projects(page=1, raw_data=True)
        projects = (resp or {}).get("data") or []
        with open(os.path.join(HERE, "anycubic_historie.json"), "w", encoding="utf-8") as fh:
            json.dump(resp, fh, ensure_ascii=False, indent=2)

        print(f"=== {len(projects)} Drucke in der Historie, die neuesten 10 ===")
        for p in projects[:10]:
            print(f"{ts(p.get('create_time'))} | {p.get('printer_name') or p.get('machine_name')} | "
                  f"{STATUS.get(p.get('print_status'), p.get('print_status'))} {p.get('progress')}% | "
                  f"{p.get('gcode_name')}")

        for p in projects[:2]:
            print(f"\n=== Details: {p.get('gcode_name')} ===")
            print("Hauptfelder:", ", ".join(sorted(p.keys())))
            shown = 0
            for path, val in walk(p):
                print(f"  {path} = {str(val)[:80]}")
                shown += 1
                if shown >= 60:
                    print("  ... (gekuerzt)")
                    break

        print("\nFertig. Rohdaten liegen in anycubic_historie.json (nur auf diesem PC).")


if __name__ == "__main__":
    run(main())
