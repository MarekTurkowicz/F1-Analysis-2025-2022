"""Przypadki brzegowe kontraktu change-next-3-v0.1. Dane wyłącznie sztuczne."""
import unittest

import pyarrow as pa

import run_pipeline  # Ustawia ścieżkę pakietu tak jak uruchomienie z terminala.
from f1_analysis.stages.labels import SPEED, annotate


def sequence(count=10, driver="AAA"):
    return [
        {"RaceId": "2025/Test", "DriverId": driver, "LapNumber": lap,
         "TrackStatus": "1", "LapTime": float(100 - lap), "Rainfall": False,
         "Time": 100 * lap, "WeatherTime": 100 * lap - 10,
         "Compound": "MEDIUM", "Stint": 1, "TyreLife": lap,
         "PitInTime": None, "PitOutTime": None, SPEED: 120.0 + lap}
        for lap in range(1, count + 1)
    ]


def stop(rows, number=5, compound="MEDIUM"):
    rows[number - 1]["PitInTime"] = 490.0
    rows[number]["PitOutTime"] = 515.0
    for row in rows[number:]:
        row.update(Compound=compound, Stint=2, TyreLife=row["LapNumber"] - number)


def by_lap(rows):
    return {r["LapNumber"]: r for r in annotate(pa.Table.from_pylist(rows)).to_pylist()}


class LabelTests(unittest.TestCase):
    def test_sc_same_compound_and_confirmation_after_window(self):
        rows = sequence(14)
        stop(rows, 7)
        for row, flag in zip(rows[6:10], ["124", "4", "4", "41"]):
            row["TrackStatus"] = flag
        out = by_lap(rows[::-1])
        self.assertEqual(len(out), 14)
        self.assertEqual([out[i]["ChangeNext3"] for i in range(3, 8)], [0, 1, 1, 1, 0])
        self.assertEqual(out[7]["EventReason"], "same_compound")
        self.assertFalse(any(out[i]["Eligible"] for i in range(7, 11)))
        self.assertEqual(out[8]["StintId"], "2025/Test/AAA/8")
        self.assertEqual(out[11]["SegmentId"], "2025/Test/AAA/11")
        self.assertIsNone(out[11]["LapTimeTrend3"])
        self.assertIsNone(out[11]["CornerSpeedDelta"])
        self.assertEqual(out[12]["LapTimeTrend3"], -1.0)

    def test_different_compound_used_set(self):
        rows = sequence()
        stop(rows, compound="HARD")
        rows[5]["TyreLife"] = 8
        self.assertEqual(by_lap(rows)[5]["ChangeEvent"], 1)

    def test_drive_through_breaks_timing_history_only(self):
        rows = sequence()
        rows[4]["PitInTime"] = 480
        rows[5]["PitOutTime"] = 501
        out = by_lap(rows)
        self.assertEqual(out[5]["EventReason"], "pit_no_change")
        self.assertEqual(out[2]["ChangeNext3"], 0)
        self.assertEqual(out[4]["StintId"], out[7]["StintId"])
        self.assertNotEqual(out[4]["SegmentId"], out[7]["SegmentId"])
        self.assertIsNone(out[7]["LapTimeTrend3"])

    def test_uncertain_events_are_not_negatives(self):
        for changes in ({"PitOutTime": None}, {"PitOutTime": 480.0}, {"Compound": None},
                        {"TyreLife": 6}, {"Stint": 1}, {"Stint": None}):
            with self.subTest(changes=changes):
                rows = sequence()
                stop(rows)
                rows[5].update(changes)
                out = by_lap(rows)
                self.assertIsNone(out[5]["ChangeEvent"])
                self.assertIsNone(out[2]["ChangeNext3"])
                self.assertEqual(out[2]["LabelReason"], "uncertain_event")
                self.assertIsNone(out[6]["StintId"])

    def test_unpaired_exit_and_change_under_red_flag(self):
        rows = sequence()
        rows[5]["PitOutTime"] = 510.0
        self.assertIsNone(by_lap(rows)[5]["ChangeEvent"])
        rows[5].update(PitOutTime=None, Compound="SOFT", TrackStatus="5")
        self.assertIsNone(by_lap(rows)[5]["ChangeEvent"])
        self.assertFalse(by_lap(rows)[6]["Eligible"])

    def test_no_full_horizon_even_with_confirmed_change(self):
        rows = sequence(6)
        stop(rows)
        out = by_lap(rows)
        self.assertEqual(out[3]["ChangeNext3"], 1)
        self.assertEqual([out[i]["ChangeNext3"] for i in [4, 5, 6]], [None] * 3)
        self.assertIsNone(by_lap(rows[:5])[2]["ChangeNext3"])
        self.assertEqual(by_lap(sequence(5))[2]["ChangeNext3"], 0)

    def test_gap_is_not_closed_by_shifting_rows(self):
        rows = sequence()
        del rows[4]
        out = by_lap(rows)
        self.assertEqual(out[3]["LabelReason"], "incomplete_window")
        self.assertIsNone(out[6]["StintId"])
        self.assertIsNone(out[6]["LapTimeTrend3"])
        self.assertEqual(out[7]["CornerSpeedDelta"], 1.0)

    def test_future_changes_do_not_affect_features_or_eligibility(self):
        rows = sequence()
        before = by_lap(rows[:4])[4]
        stop(rows)
        after = by_lap(rows)[4]
        self.assertNotEqual(before["ChangeNext3"], after["ChangeNext3"])
        for field in ("Eligible", "ExclusionReason", "StintId", "SegmentId",
                      "LapTimeTrend3", SPEED, "CornerSpeedDelta"):
            self.assertEqual(before[field], after[field], field)

    def test_weather_gaps_and_track_status_reset_segment(self):
        for changes in ({"Rainfall": True}, {"Rainfall": None}, {"WeatherTime": 501},
                        {"TrackStatus": "2"}, {"TrackStatus": "167"}, {"TrackStatus": None},
                        {"LapTime": None}, {"TyreLife": None}, {"Compound": "UNKNOWN"}):
            with self.subTest(changes=changes):
                rows = sequence()
                rows[4].update(changes)
                out = by_lap(rows)
                self.assertIsNone(out[6]["LapTimeTrend3"])
                self.assertNotEqual(out[4]["SegmentId"], out[6]["SegmentId"])

    def test_trend_uses_only_last_three_contiguous_laps(self):
        rows = sequence()
        rows[2]["LapTime"] = 100.0
        rows[3]["LapTime"] = 105.0
        rows[4]["LapTime"] = 94.0
        rows[3][SPEED] = None
        out = by_lap(rows)
        self.assertEqual(out[5]["LapTimeTrend3"], -3.0)
        self.assertIsNone(out[5]["CornerSpeedDelta"])

    def test_no_bleed_between_drivers_or_races(self):
        a, b, c = sequence(4), sequence(8, "BBB"), sequence(8)
        stop(b)
        for row in c:
            row["RaceId"] = "2024/Test"
        data = annotate(pa.Table.from_pylist(b + a + c)).to_pylist()
        self.assertEqual([r["ChangeNext3"] for r in data if r["LapNumber"] == 2], [0, None, 1])
        with self.assertRaisesRegex(ValueError, "klucz"):
            by_lap(a + a)
