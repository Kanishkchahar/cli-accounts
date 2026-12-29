"""Quota payloads are synthetic. Tests run offline."""

import json
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
with patch.object(sys, "path", [str(BIN), *sys.path]):
    from cli_accounts_display import plain, terminal_size

    raw_windows = runpy.run_path(str(BIN / "codex-use"))["windows"]
    raw_agy_usage = runpy.run_path(str(BIN / "agy-use"))["format_usage"]


def windows(doc):
    return [plain(item) for item in raw_windows(doc)]


def agy_usage(doc):
    return [plain(item) for item in raw_agy_usage(doc)]


class TerminalSizeTest(unittest.TestCase):
    def test_uninitialized_pty_dimensions(self):
        with patch("shutil.get_terminal_size", return_value=(0, 0)):
            self.assertEqual(terminal_size(), (80, 24))
        with patch("shutil.get_terminal_size", return_value=(44, 0)):
            self.assertEqual(terminal_size(), (44, 24))


class QuotaWindowsTest(unittest.TestCase):
    def test_free_single_monthly(self):
        doc = {
            "plan_type": "free",
            "rate_limit": {
                "primary_window": {
                    "limit_window_seconds": 2592000,
                    "used_percent": 25,
                    "reset_after_seconds": 90000,
                },
                "secondary_window": None,
            },
        }
        self.assertEqual(windows(doc), ["Monthly left  75% (resets in 1d 1h)"])

    def test_single_weekly_in_primary(self):
        self.assertEqual(
            windows(
                {
                    "rate_limit": {
                        "primary_window": {
                            "limit_window_seconds": 604800,
                            "used_percent": 0,
                        }
                    }
                }
            ),
            ["Weekly left 100%"],
        )

    def test_two_windows_and_utc_reset(self):
        doc = {
            "rate_limit": {
                "secondary_window": {
                    "limit_window_seconds": 604800,
                    "used_percent": 100,
                    "reset_at": 1000 + 86400 * 3 + 3600 * 2,
                },
                "primary_window": {
                    "limit_window_seconds": 18000,
                    "used_percent": 21,
                    "reset_after_seconds": 3720,
                },
            }
        }
        with patch("time.time", return_value=1000):
            self.assertEqual(
                windows(doc),
                [
                    "5h left  79% (resets in 1h 2m)",
                    "Weekly left   0% (resets in 3d 2h)",
                ],
            )
            groups = [
                {
                    "name": "Gemini Models",
                    "buckets": [
                        {
                            "window": "weekly",
                            "remaining_fraction": 0,
                            "reset_time": "1970-01-04T02:16:40Z",
                        }
                    ],
                }
            ]
            self.assertEqual(
                agy_usage(json.dumps({"groups": groups})),
                ["Weekly left   0% (resets in 3d 2h)"],
            )

    def test_missing_values_are_not_full_limits(self):
        self.assertEqual(
            windows({"rate_limit": {"primary_window": None}}), ["Quota unavailable"]
        )
        self.assertEqual(
            windows(
                {
                    "rate_limit": {
                        "monthly_window": {
                            "used_percent": None,
                            "reset_after_seconds": 30,
                        }
                    }
                }
            ),
            ["Monthly left    ? (resets in <1m)"],
        )
        self.assertEqual(
            windows(
                {
                    "rate_limit": {
                        "primary_window": {
                            "used_percent": 40,
                            "reset_after_seconds": 18000,
                        }
                    }
                }
            ),
            ["Quota left  60% (resets in 5h 0m)"],
        )
        self.assertEqual(
            agy_usage('{"groups":[{"buckets":[{"window":"weekly"}]}]}'),
            ["Weekly left    ?"],
        )
