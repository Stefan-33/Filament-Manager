import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import booking  # noqa: E402

ACE = [  # wie die Cloud die ACE des Kobra X meldet
    {"index": 0, "type": "PLA", "color": [146, 121, 104]},
    {"index": 1, "type": "PLA", "color": [0, 150, 57]},
    {"index": 2, "type": "PLA Silk", "color": [33, 39, 33]},
    {"index": 3, "type": "PLA Silk", "color": [124, 77, 58]},
]
SPOOLS = {f"s{i}": {"id": f"s{i}", "brand": "Anycubic", "material": m, "color": f"Farbe {i}",
                    "hex": "#123456", "total": 1000, "rest": 800, "price": 20}
          for i, m in enumerate(["PLA", "PLA", "PLA Silk", "PLA Silk", "PLA"])}
SLOTS = ["s0", "s1", "s2", "s3", "s4"]


def paints(*rows):
    return json.dumps({"paint_infos": [
        {"filament_used": g, "material_type": "PLA", "paint_color": c, "paint_index": i}
        for i, (g, c) in enumerate(rows)]})


def test_kobra3_done_books_full_grams_on_slot5():
    p = {"id": 1, "print_status": 2, "printer_name": "Anycubic Kobra 3 V2", "gcode_name": "Grinch",
         "slice_param": paints((228.56, [0, 150, 57])), "slice_result": '{"used_filament": 76.63}',
         "settings": '{"supplies_usage": 76670}', "print_time": 296, "create_time": 1797600000}
    doc, deltas = booking.book(p, SLOTS, SPOOLS, [])
    assert deltas == {"s4": 228.6}
    assert doc["check"] is False and doc["printer"] == "Kobra 3 V2"
    assert doc["cost"] == round(20 / 1000 * 228.6, 2)


def test_cancelled_uses_real_length():
    p = {"id": 2, "print_status": 3, "printer_name": "Anycubic Kobra 3 V2",
         "slice_param": paints((100, [0, 0, 0])), "slice_result": '{"used_filament": 40}',
         "settings": '{"supplies_usage": 10000}', "progress": 80}
    _, deltas = booking.book(p, SLOTS, SPOOLS, [])
    assert deltas == {"s4": 25.0}


def test_cancelled_at_zero_books_nothing():
    p = {"id": 3, "print_status": 3, "printer_name": "Anycubic Kobra X",
         "slice_param": paints((14.83, [0, 0, 0]), (12.05, [255, 255, 255])),
         "slice_result": '{"used_filament": 17.77}', "settings": '{"supplies_usage": 0}'}
    doc, deltas = booking.book(p, SLOTS, SPOOLS, ACE)
    assert deltas == {} and doc["uses"] == []


def test_kobra_x_multicolor_guesses_by_colour_and_flags_check():
    p = {"id": 4, "print_status": 2, "printer_name": "Anycubic Kobra X",
         "slice_param": paints((38.98, [139, 90, 43]), (128.43, [94, 158, 58]), (5.17, [20, 20, 22]), (51.21, [184, 144, 79]))}
    doc, deltas = booking.book(p, SLOTS, SPOOLS, ACE)
    assert [u["slot"] for u in doc["uses"]] == [3, 1, 2, 0]
    assert doc["check"] is True
    assert round(sum(deltas.values()), 1) == round(38.98 + 128.43 + 5.17 + 51.21, 1)


def test_empty_slot_is_flagged_not_lost():
    p = {"id": 5, "print_status": 2, "printer_name": "Anycubic Kobra 3 V2", "slice_param": paints((10, [0, 0, 0]))}
    doc, deltas = booking.book(p, ["", "", "", "", ""], SPOOLS, [])
    assert deltas == {} and doc["check"] is True and doc["uses"][0]["g"] == 10


def test_running_print_is_not_booked():
    assert booking.book({"print_status": 1}, SLOTS, SPOOLS, ACE) is None
