"""Spulwerk: lokaler Server fuer PC und Handy.

Start:  py server.py   (oder start.bat doppelklicken)
Dann im Browser:  http://localhost:8765   (Handy im selben WLAN: Adresse steht im Fenster)
"""

import asyncio
import json
import logging
import os
import socket
import sys

from aiohttp import ClientSession, web

from cloud import CloudSync
import notify
from store import COLLECTIONS, Store

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("SPULWERK_PORT", "8765"))
DB_PATH = os.environ.get("SPULWERK_DB", os.path.join(HERE, "data", "spulwerk.db"))
NO_CLOUD = os.environ.get("SPULWERK_NO_CLOUD") == "1"


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


routes = web.RouteTableDef()


@routes.get("/")
async def index(request):
    return web.FileResponse(os.path.join(HERE, "static", "index.html"),
                            headers={"Cache-Control": "no-store"})


routes.static("/static", os.path.join(HERE, "static"))


@routes.get("/api/state")
async def state(request):
    st = request.app["store"]
    data = st.state()
    data["cloud"] = st.kv_get("cloud", {}) or {}
    data["lan"] = f"http://{lan_ip()}:{PORT}"
    return web.json_response(data)


@routes.get("/api/rev")
async def rev(request):
    return web.json_response({"rev": request.app["store"].rev()})


@routes.put("/api/doc/{coll}/{id}")
async def put_doc(request):
    coll, doc_id = request.match_info["coll"], request.match_info["id"]
    if coll not in COLLECTIONS:
        raise web.HTTPNotFound()
    doc = await request.json()
    if not isinstance(doc, dict):
        raise web.HTTPBadRequest()
    doc["id"] = doc_id
    request.app["store"].put(coll, doc)
    return web.json_response({"rev": request.app["store"].rev()})


@routes.delete("/api/doc/{coll}/{id}")
async def del_doc(request):
    coll = request.match_info["coll"]
    if coll not in COLLECTIONS:
        raise web.HTTPNotFound()
    request.app["store"].delete(coll, request.match_info["id"])
    return web.json_response({"rev": request.app["store"].rev()})


@routes.put("/api/settings")
async def put_settings(request):
    s = await request.json()
    if not isinstance(s, dict):
        raise web.HTTPBadRequest()
    request.app["store"].save_settings(s)
    return web.json_response({"rev": request.app["store"].rev()})


@routes.post("/api/notify-test")
async def notify_test(request):
    body = await request.json()
    cfg = dict(request.app["store"].settings())
    if isinstance(body, dict) and body.get("ntfy"):
        cfg["ntfy"] = body["ntfy"]
    if not notify.topic_of(cfg):
        return web.json_response({"ok": False, "error": "Kein gültiges Thema"})
    session = request.app.get("http")
    own = session is None
    if own:
        session = ClientSession()
    try:
        ok = await notify.send(session, cfg, "Spulwerk", "Test: Die Handy-Nachrichten funktionieren.", ["tada"])
    finally:
        if own:
            await session.close()
    return web.json_response({"ok": ok, "error": "" if ok else "ntfy nicht erreichbar"})


@routes.post("/api/sync")
async def sync_now(request):
    sync = request.app.get("sync")
    if sync:
        sync.wake.set()
    return web.json_response({"ok": bool(sync)})


async def backups(app):
    while True:
        try:
            app["store"].daily_backup()
        except Exception:  # noqa: BLE001
            logging.exception("Sicherung fehlgeschlagen")
        await asyncio.sleep(6 * 3600)


async def on_start(app):
    app["tasks"] = [asyncio.create_task(backups(app))]
    if not NO_CLOUD:
        app["http"] = ClientSession()
        app["sync"] = CloudSync(app["store"], app["http"])
        app["tasks"].append(asyncio.create_task(app["sync"].run()))


async def on_stop(app):
    for t in app.get("tasks", []):
        t.cancel()
    if app.get("http"):
        await app["http"].close()


def make_app(db_path=DB_PATH):
    app = web.Application(client_max_size=20 * 1024 * 1024)
    app["store"] = Store(db_path)
    app.add_routes(routes)
    app.on_startup.append(on_start)
    app.on_cleanup.append(on_stop)
    return app


def main():
    fmt = dict(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    if sys.stdout is None or sys.stderr is None:
        # Ohne Fenster gestartet (Autostart): Meldungen in eine Datei schreiben.
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        logfile = os.path.join(os.path.dirname(DB_PATH), "spulwerk.log")
        if os.path.exists(logfile) and os.path.getsize(logfile) > 1_000_000:
            os.replace(logfile, logfile + ".alt")
        logging.basicConfig(filename=logfile, encoding="utf-8", **fmt)
    else:
        logging.basicConfig(**fmt)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
    print("=" * 60)
    print(" Spulwerk laeuft. Dieses Fenster offen lassen.")
    print(f"  PC:    http://localhost:{PORT}")
    print(f"  Handy: http://{lan_ip()}:{PORT}  (im selben WLAN)")
    print(" Beenden: Fenster schliessen.")
    print("=" * 60)
    kw = {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
    asyncio.run(_serve(), **kw)


async def _serve():
    runner = web.AppRunner(make_app())
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    await asyncio.Event().wait()


if __name__ == "__main__":
    main()


__all__ = ["make_app", "json"]
