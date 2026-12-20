"""Handy-Nachrichten ueber ntfy (https://ntfy.sh).

Der Nutzer installiert die App "ntfy" auf dem Handy und abonniert dort ein
Thema (einen geheimen Namen). Spulwerk schickt an dieses Thema. Es wird nur
die Nachricht selbst uebertragen: Druckname, Gramm, Spulenname.
"""

import logging
import re

log = logging.getLogger("spulwerk.notify")
SERVER = "https://ntfy.sh"
TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


def topic_of(settings):
    t = str((settings or {}).get("ntfy") or "").strip()
    return t if TOPIC_RE.match(t) else ""


async def send(session, settings, title, message, tags=None):
    """Schickt eine Nachricht. Gibt True zurueck, wenn ntfy sie angenommen hat."""
    topic = topic_of(settings)
    if not topic or session is None:
        return False
    body = {"topic": topic, "title": title, "message": message}
    if tags:
        body["tags"] = list(tags)
    try:
        async with session.post(SERVER, json=body, timeout=15) as r:
            return r.status < 300
    except Exception as exc:  # noqa: BLE001
        log.info("ntfy nicht erreichbar: %s", type(exc).__name__)
        return False
