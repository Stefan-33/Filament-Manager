import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
from cloud import CloudSync  # noqa: E402
from store import Store  # noqa: E402

P = lambda pid, status, created, grams=50.0: {  # noqa: E731
    "id": pid, "print_status": status, "printer_name": "Anycubic Kobra 3 V2", "printer_id": 7,
    "create_time": created, "gcode_name": f"druck{pid}",
    "slice_param": json.dumps({"paint_infos": [{"filament_used": grams, "material_type": "PLA",
                                                "paint_color": [0, 0, 0], "paint_index": 0}]})}


def setup(tmp_path):
    st = Store(str(tmp_path / "t.db"))
    st.put("spools", {"id": "w", "brand": "A", "material": "PLA", "color": "Weiss", "total": 1000, "rest": 500, "price": ""})
    st.save_settings({"slots": ["", "", "", "", "w"]})
    return st, CloudSync(st, None)


def test_old_history_ignored_new_booked_once(tmp_path):
    st, sync = setup(tmp_path)
    st.kv_set("since", 1000)
    sync._book([P(1, 2, 500), P(2, 2, 1500)], [])
    assert st.get("prints", "ac1") is None
    assert st.get("prints", "ac2")["uses"][0]["sid"] == "w"
    assert st.get("spools", "w")["rest"] == 450
    sync._book([P(2, 2, 1500)], [])  # zweiter Lauf: nichts doppelt
    assert st.get("spools", "w")["rest"] == 450


def test_deleted_print_is_not_rebooked(tmp_path):
    st, sync = setup(tmp_path)
    st.kv_set("since", 0)
    sync._book([P(3, 2, 10)], [])
    st.delete("prints", "ac3")
    sync._book([P(3, 2, 10)], [])
    assert st.get("prints", "ac3") is None


def test_print_running_at_setup_is_booked_when_done(tmp_path):
    st, sync = setup(tmp_path)
    st.kv_set("since", 1000)
    sync._book([P(4, 1, 900)], [])
    sync._book([P(4, 2, 900)], [])
    assert st.get("prints", "ac4") is not None


def test_backup(tmp_path):
    st, _ = setup(tmp_path)
    assert os.path.exists(st.daily_backup())
