"""Abgleich mit der Anycubic Cloud (nur lesen).

Holt alle paar Minuten:
  * was in den ACE-Slots und am Kobra 3 V2 steckt,
  * die Druckhistorie, und bucht fertige oder abgebrochene Drucke.

Angemeldet wird mit dem Token aus Anycubic Slicer Next auf diesem PC. Er wird nur
an Anycubic geschickt und nie gespeichert oder angezeigt.
"""

import asyncio
import base64
import glob
import json
import logging
import os
import re
import time

import booking
import notify

log = logging.getLogger("spulwerk.cloud")
JWT_RE = re.compile(rb"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}")
INTERVAL = 180  # Sekunden


def jwt_exp(token):
    try:
        payload = token.split(b".")[1]
        payload += b"=" * (-len(payload) % 4)
        return int(json.loads(base64.urlsafe_b64decode(payload)).get("exp", 0)) or None
    except Exception:  # noqa: BLE001
        return None


def find_tokens():
    base = os.path.join(os.environ.get("APPDATA", ""), "AnycubicSlicerNext")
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
    return [t.decode() for t, _ in sorted(found.items(), key=lambda kv: -kv[1])]


def _slot(s):
    return {"index": s.get("index"), "type": s.get("type") or "", "hex": booking.to_hex(s.get("color")),
            "color": s.get("color"), "brand": s.get("brand_name") or ""}


class CloudSync:
    def __init__(self, store, session):
        self.store = store
        self.session = session
        self.api = None
        self.wake = asyncio.Event()
        self.events = []  # (titel, text, tags) fuer Handy-Nachrichten

    def status(self, **kw):
        st = self.store.kv_get("cloud", {}) or {}
        st.update(kw)
        self.store.kv_set("cloud", st, bump=True)

    async def login(self):
        import aiohttp
        from anycubic_cloud_api import AnycubicAPI, AnycubicAuthMode
        for tok in find_tokens()[:5]:
            jar = aiohttp.CookieJar()
            api = AnycubicAPI(session=self.session, cookie_jar=jar)
            api.set_authentication(auth_token=tok, auth_mode=AnycubicAuthMode.SLICER)
            try:
                if await api.check_api_tokens():
                    return api
            except Exception as exc:  # noqa: BLE001
                log.info("Token abgelehnt: %s", type(exc).__name__)
        return None

    async def run(self):
        while True:
            try:
                await self.once()
            except Exception as exc:  # noqa: BLE001
                log.exception("Abgleich fehlgeschlagen")
                self.api = None
                self.status(ok=False, error=f"Abgleich fehlgeschlagen ({type(exc).__name__})", time=int(time.time()))
            try:
                await asyncio.wait_for(self.wake.wait(), INTERVAL)
            except asyncio.TimeoutError:
                pass
            self.wake.clear()

    async def once(self):
        if self.api is None:
            self.api = await self.login()
        if self.api is None:
            self.status(ok=False, time=int(time.time()),
                        error="Keine Anmeldung gefunden: Anycubic Slicer Next starten und einloggen.")
            return

        printers = await self._printers()
        resp = await self.api.list_all_projects(page=1, raw_data=True)
        projects = (resp or {}).get("data") or []
        booked = self._book(projects, printers)
        printing = self._printing(projects, printers)
        self.status(ok=True, error="", time=int(time.time()), printers=printers, printing=printing,
                    lastBooked=booked or (self.store.kv_get("cloud", {}) or {}).get("lastBooked", []))
        await self.flush()

    async def flush(self):
        events, self.events = self.events, []
        cfg = self.store.settings()
        for title, text, tags in events:
            await notify.send(self.session, cfg, title, text, tags)

    def _printing(self, projects, printers):
        ace_by_printer = {p["id"]: p["ace"] for p in printers}
        cfg = self.store.settings()
        spools = self.store.all("spools")
        out = []
        for p in projects:
            if p.get("print_status") != 1:
                continue
            needs = booking.need(p, ace_by_printer.get(p.get("printer_id"), []))
            short = booking.shortages(needs, cfg["slots"], spools)
            out.append({"name": p.get("gcode_name"), "printer": p.get("printer_name"),
                        "progress": p.get("progress"), "need": needs, "short": short})
            key = f"warned:{p.get('id')}"
            if short and not self.store.kv_get(key):
                self.store.kv_set(key, 1)
                lines = [f"{booking.SLOT_NAMES[x['slot']]}: {x['name']} hat {x['rest']} g, gebraucht ~{x['need']} g"
                         for x in short]
                self.events.append(("Filament reicht nicht", f"{p.get('gcode_name')}\n" + "\n".join(lines),
                                    ["warning"]))
        return out

    async def _printers(self):
        raw = await self.api.list_my_printers(raw_data=True)
        out = []
        for pr in (raw or {}).get("data") or []:
            entry = {"id": pr.get("id"), "name": pr.get("name") or pr.get("model"), "ace": [], "external": None,
                     "busy": pr.get("reason") == "busy" or pr.get("is_printing") == 2}
            boxes = pr.get("multi_color_box") or []
            if boxes:
                entry["ace"] = [_slot(s) for s in boxes[0].get("slots") or []]
            try:
                info = await self.api.printer_info_for_id(pr.get("id"), raw_data=True)
                ext = ((info or {}).get("data") or {}).get("external_shelves") or {}
                if ext.get("type"):
                    entry["external"] = _slot(ext)
            except Exception:  # noqa: BLE001
                pass
            out.append(entry)
        return out

    def _book(self, projects, printers):
        store = self.store
        since = store.kv_get("since")
        if since is None:
            since = int(time.time())
            store.kv_set("since", since)
        done = set(store.kv_get("booked", []) or [])
        ace_by_printer = {p["id"]: p["ace"] for p in printers}
        names = []
        for p in projects:
            pid = str(p.get("id"))
            watch_key = f"watch:{pid}"
            if p.get("print_status") == 1:
                if store.kv_get(watch_key) is None:
                    store.kv_set(watch_key, ace_by_printer.get(p.get("printer_id"), []))
                continue
            if pid in done or p.get("print_status") not in (booking.DONE, booking.CANCELLED):
                continue
            watched = store.kv_get(watch_key)
            if (p.get("create_time") or 0) < since and watched is None:
                continue
            if store.get("prints", "ac" + pid):
                done.add(pid)
                continue
            ace = watched if watched else ace_by_printer.get(p.get("printer_id"), [])
            result = booking.book(p, store.settings()["slots"], store.all("spools"), ace)
            done.add(pid)
            if result is None:
                continue
            doc, deltas = result
            if not doc["uses"]:
                continue
            before = {sid: dict(store.get("spools", sid) or {}) for sid in deltas}
            store.book(doc, deltas)
            names.append(doc["name"])
            grams = round(sum(u["g"] for u in doc["uses"]))
            self.events.append(("Druck " + ("abgebrochen" if doc["status"] == "abgebrochen" else "fertig"),
                                f"{doc['name']}\n{doc['printer']} · {grams} g abgezogen"
                                + (" · bitte prüfen" if doc["check"] else ""), ["white_check_mark"]))
            low_default = float(store.settings().get("lowAt") or 0)
            for sid, old in before.items():
                new = store.get("spools", sid)
                if not old or not new:
                    continue
                lim = float(new["lowAt"]) if new.get("lowAt") not in ("", None) else low_default
                if float(old.get("rest") or 0) > lim >= float(new.get("rest") or 0):
                    self.events.append(("Spule fast leer", f"{booking.spool_name(new)}: noch {round(float(new['rest']))} g",
                                        ["warning"]))
            log.info("Gebucht: %s %s", doc["name"], deltas)
        store.kv_set("booked", sorted(done))
        return names
