from decimal import Decimal, localcontext
import unittest

from hum_local.pause_alignment import compare_pause_edges


def edges(*times):
    return [(("pause", "resume")[i % 2], Decimal(t)) for i, t in enumerate(times)]


def compare(host, stored, delay="0", uncertainty="0", bounds=None):
    return compare_pause_edges(host, stored, max_host_delay_s=Decimal(delay),
                               stored_edge_uncertainty_s=Decimal(uncertainty),
                               search_bounds=tuple(map(Decimal, bounds)) if bounds else None)


class PauseAlignment(unittest.TestCase):
    def test_common_offset_uses_late_host_notifications_and_two_sided_stored_error(self):
        result = compare(edges("14.05", "17.10", "19.2", "21"),
                         edges("4", "7", "9", "11"), delay=".2", uncertainty=".1")
        self.assertEqual((result["state"], result["offset_min_s"], result["offset_max_s"]),
                         ("compatible", "9.9", "10.1"))
        self.assertEqual(result["host_edge_count"], result["stored_edge_count"])
        self.assertEqual(result["edge_bounds"][0], {
            "kind": "pause", "host_time_s": "14.05", "stored_time_s": "4",
            "offset_min_s": "9.75", "offset_max_s": "10.15",
        })
        self.assertEqual(len(result["edge_bounds"]), 4)

    def test_closed_intersection_accepts_one_time_and_independent_prior_can_narrow_it(self):
        host, saved = edges("10", "14"), edges("12", "15")
        exact = compare(host, saved, delay="1", bounds=("-2", "20"))
        self.assertEqual((exact["state"], exact["offset_min_s"], exact["offset_max_s"]),
                         ("compatible", "-2", "-2"))
        rejected = compare(host, saved, delay="1", bounds=("-1.99999", "0"))
        self.assertEqual(rejected["state"], "incompatible")
        self.assertIsNone(rejected["offset_min_s"])
        bounded = compare(edges("4", "6"), edges("2", "4"), delay="1", bounds=("1.125", "1.625"))
        self.assertEqual((bounded["offset_min_s"], bounded["offset_max_s"]), ("1.125", "1.625"))

    def test_different_pause_durations_cannot_share_offset(self):
        result = compare(edges("10", "11"), edges("3", "9"), delay=".2", uncertainty=".1")
        self.assertEqual(result["state"], "incompatible")
        self.assertIsNone(result["offset_min_s"])
        self.assertIsNone(result["offset_max_s"])
        self.assertEqual(len(result["edge_bounds"]), 2)

    def test_time_tied_host_notifications_keep_their_recorded_order(self):
        result = compare(edges("8", "8"), edges("2", "3"), delay="1")
        self.assertEqual((result["state"], result["offset_min_s"], result["offset_max_s"]),
                         ("compatible", "5", "5"))

    def test_nothing_observed_and_partial_patterns_never_create_estimated_offsets(self):
        for prior in (None, ("4", "4")):
            result = compare([], [], bounds=prior)
            self.assertEqual(result["state"], "underdetermined")
            self.assertIsNone(result["offset_min_s"])
            self.assertEqual(result["edge_bounds"], [])
        resume = [("resume", Decimal(3))]
        for host, saved in ((edges("1", "2"), []), ([], edges("1", "2")), (edges("1"), resume),
                            (edges("1"), edges("2")), (resume, resume),
                            (edges("1", "2", "3", "4"), edges("3", "4"))):
            with self.subTest(host=host, saved=saved):
                result = compare(host, saved, bounds=("-1", "1"))
                self.assertEqual(result["state"], "unmatched_pauses")
                self.assertEqual((result["host_edge_count"], result["stored_edge_count"]), (len(host), len(saved)))
                self.assertIsNone(result["offset_max_s"])
                self.assertEqual(result["edge_bounds"], [])

    def test_decimal_precision_is_independent_of_callers_context(self):
        host = edges("1000.00000000000000000000000000000006", "1001.00000000000000000000000000000006")
        saved = edges("1000.00000000000000000000000000000001", "1001.00000000000000000000000000000001")
        with localcontext() as context:
            context.prec = 3
            result = compare(host, saved)
        self.assertEqual(result["state"], "compatible")
        self.assertEqual(Decimal(result["offset_min_s"]), Decimal("5e-32"))
        self.assertEqual(result["offset_min_s"], result["offset_max_s"])

    def test_order_times_and_uncertainty_are_validated_before_reporting(self):
        invalid_edges = [edges("1", "0"), edges("-1", "1"), edges("NaN"), edges("Inf"),
                         [("pause", Decimal(1)), ("pause", Decimal(2))],
                         [("stop", Decimal(1))], [("pause",)], [None]]
        for invalid in invalid_edges:
            with self.subTest(edges=invalid):
                with self.assertRaises(ValueError):
                    compare(invalid, [])
                with self.assertRaises(ValueError):
                    compare([], invalid)
        for kwargs in ({"delay": "-1"}, {"uncertainty": "-1"}, {"delay": "Infinity"},
                       {"uncertainty": "NaN"}, {"bounds": ("3", "2")}, {"bounds": ("-Inf", "42")}):
            with self.subTest(args=kwargs), self.assertRaises(ValueError):
                compare([], [], **kwargs)
