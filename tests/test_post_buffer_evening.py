from __future__ import annotations

import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import post_buffer_evening as evening


JST = ZoneInfo("Asia/Tokyo")


class EveningXDelayTests(unittest.TestCase):
    def test_after_midnight_uses_previous_evening_refresh(self):
        now = datetime(2026, 10, 16, 0, 11, tzinfo=JST)
        self.assertEqual(
            evening.required_evening_refresh_time(now),
            datetime(2026, 10, 15, 19, 0, tzinfo=JST),
        )

    def test_daytime_run_uses_same_day_refresh(self):
        now = datetime(2026, 10, 16, 20, 0, tzinfo=JST)
        self.assertEqual(
            evening.required_evening_refresh_time(now),
            datetime(2026, 10, 16, 19, 0, tzinfo=JST),
        )

    def test_delayed_morning_and_early_evening_skip_without_network(self):
        for hour, minute in ((6, 0), (8, 30), (12, 0), (19, 0), (19, 29)):
            with (
                self.subTest(hour=hour, minute=minute),
                mock.patch.object(evening.buffer, "fetch_today_social") as fetch,
                mock.patch.object(evening.buffer, "discover_x_channel") as discover,
                mock.patch.object(evening.buffer, "publish_now") as publish,
            ):
                evening.main(datetime(2026, 12, 1, hour, minute, tzinfo=JST))
                fetch.assert_not_called()
                discover.assert_not_called()
                publish.assert_not_called()

    def test_allowed_windows_keep_existing_refresh_and_deduplication(self):
        for hour, minute, expected_day in ((19, 30, 1), (23, 59, 1), (0, 0, 30), (5, 59, 30)):
            current = datetime(2026, 12, 1, hour, minute, tzinfo=JST)
            expected = (datetime(2026, 11, 30, 19, tzinfo=JST) if expected_day == 30
                        else datetime(2026, 12, 1, 19, tzinfo=JST))
            with (
                self.subTest(hour=hour, minute=minute),
                mock.patch.object(evening.buffer, "fetch_today_social", return_value={}) as fetch,
                mock.patch.object(evening, "build_evening_text", return_value="post"),
                mock.patch.object(evening.buffer, "discover_x_channel",
                                  return_value=("org", "name", {"id": "channel"})),
                mock.patch.object(evening.buffer, "was_already_posted", return_value=True),
                mock.patch.object(evening.buffer, "publish_now") as publish,
            ):
                evening.main(current)
                fetch.assert_called_once_with(not_before=expected, expected_date=expected.date().isoformat())
                publish.assert_not_called()

    def test_main_requests_payload_for_refresh_date(self):
        refresh = datetime(2026, 10, 15, 19, 0, tzinfo=JST)
        payload = {"date": "2026-10-15", "items": [{"id": "tissue"}]}
        with (
            mock.patch.object(evening, "required_evening_refresh_time", return_value=refresh),
            mock.patch.object(evening.buffer, "fetch_today_social", return_value=payload) as fetch,
            mock.patch.object(evening, "build_evening_text", return_value="post"),
            mock.patch.object(
                evening.buffer,
                "discover_x_channel",
                return_value=("org", "name", {"id": "channel", "service": "twitter", "name": "nichiyo_cost"}),
            ),
            mock.patch.object(evening.buffer, "was_already_posted", return_value=True),
        ):
            evening.main(datetime(2026, 10, 16, 0, 11, tzinfo=JST))

        fetch.assert_called_once_with(
            not_before=refresh,
            expected_date="2026-10-15",
        )


if __name__ == "__main__":
    unittest.main()
