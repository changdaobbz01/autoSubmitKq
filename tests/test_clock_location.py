import math
import unittest
from datetime import datetime
from unittest.mock import Mock, patch

from normal_clock_debug import run_normal_clock_check
from rebuild_login.server import DEFAULT_RANDOM_DELAY_ENABLED, compute_next_polling_slot


class ClockLocationTests(unittest.TestCase):
    def test_dry_run_checks_one_offset_within_50_metres(self):
        client = Mock()
        client.get_cached_session.return_value.token = "test-token"
        client.call_api.side_effect = [
            {"retContent": {"imagePath": "test-face"}},
            {"retContent": "Resolved location"},
            {"retContent": []},
        ]

        with patch("normal_clock_debug.random.random", side_effect=(0.875, 0.999999)):
            result = run_normal_clock_check(
                client,
                longitude="114",
                latitude="30",
                address="Configured location",
                randomize_location=True,
            )

        location = result["location"]
        self.assertEqual((location["originalLongitude"], location["originalLatitude"]), ("114", "30"))
        self.assertLess(float(location["longitude"]), 114)
        self.assertGreater(float(location["latitude"]), 30)
        delta_lon = math.radians(float(location["longitude"]) - 114)
        delta_lat = math.radians(float(location["latitude"]) - 30)
        distance = 6_371_000 * math.hypot(delta_lat, math.cos(math.radians(30)) * delta_lon)
        self.assertTrue(49 < distance <= 50)
        self.assertEqual(location["submitAddress"], "Configured location")
        request = client.call_api.call_args_list[1].kwargs
        self.assertEqual(request["path"], "/adPhoneSignrecordDic/getSignAddress")
        self.assertEqual(request["body"], {"longitude": location["longitude"], "latitude": location["latitude"]})
        self.assertEqual(client.call_api.call_count, 3)
        client.upload_file.assert_not_called()
        self.assertFalse(result["productionWritePerformed"])

    def test_invalid_coordinates_fail_before_any_api_call(self):
        for longitude in ("181", "nan", "abc"):
            with self.subTest(longitude=longitude):
                client = Mock()
                with self.assertRaisesRegex(ValueError, "XLSX"):
                    run_normal_clock_check(client, longitude=longitude, latitude="30", randomize_location=True)
                client.get_cached_session.assert_not_called()

    def test_default_morning_and_evening_keep_one_to_five_minute_window(self):
        accounts = [{"userAccount": f"account{index}"} for index in range(5)]
        for now_hour, base_time, first, last in (
            (7, "08:10", "08:11", "08:15"),
            (9, "18:30", "18:31", "18:35"),
        ):
            with self.subTest(base_time=base_time):
                _, slot = compute_next_polling_slot(
                    datetime(2026, 12, 28, now_hour),
                    apply_random_delay=DEFAULT_RANDOM_DELAY_ENABLED,
                    accounts=accounts,
                )
                self.assertEqual(slot["baseTime"], base_time)
                self.assertEqual(slot["accountPlans"][0]["scheduledTime"], first)
                self.assertEqual(slot["accountPlans"][-1]["scheduledTime"], last)
