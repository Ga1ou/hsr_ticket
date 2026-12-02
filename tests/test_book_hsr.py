"""Tests for the parts of the script that do not need a browser.

Run them from the project folder:
    python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import book_hsr
import settings_window


class BookHsrTestCase(unittest.TestCase):
    """Puts the settings and file locations back after each test."""

    def setUp(self):
        self.settings_before = book_hsr.current_settings()
        self.files_before = (book_hsr.SETTINGS_FILE, book_hsr.PASSENGER_FILE)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        book_hsr.SETTINGS_FILE = os.path.join(folder.name, "settings.ini")
        book_hsr.PASSENGER_FILE = os.path.join(folder.name, ".env", "passenger.ini")

    def tearDown(self):
        book_hsr.apply_settings(self.settings_before)
        book_hsr.SETTINGS_FILE, book_hsr.PASSENGER_FILE = self.files_before


class DatesTest(BookHsrTestCase):
    def test_the_site_sells_today_and_the_28_days_after(self):
        days = book_hsr.bookable_days(date(2026, 12, 2))
        self.assertEqual(days[0], date(2026, 12, 2))
        self.assertEqual(days[-1], date(2026, 12, 30))  # what the site's calendar allowed on 2026/12/02
        self.assertEqual(len(days), 29)

    def test_nearest_day_of_a_weekday(self):
        wednesday = date(2026, 12, 2)
        self.assertEqual(book_hsr.next_ride_day(wednesday, weekday=5), date(2026, 12, 5))
        self.assertEqual(book_hsr.next_ride_day(wednesday, weekday=2), wednesday)  # today counts
        self.assertEqual(book_hsr.next_ride_day(wednesday, weekday=1), date(2026, 12, 8))

    def test_the_nearest_day_can_always_be_booked(self):
        for offset in range(14):
            today = date(2026, 12, 1 + offset)
            for weekday in range(7):
                self.assertIn(book_hsr.next_ride_day(today, weekday), book_hsr.bookable_days(today))

    def test_weekday_defaults_to_the_setting(self):
        book_hsr.apply_settings({**self.settings_before, "ride_weekday": 6})
        self.assertEqual(book_hsr.next_ride_day(date(2026, 12, 2)), date(2026, 12, 6))


class SettingsTest(BookHsrTestCase):
    def test_the_defaults_are_valid(self):
        book_hsr.check_settings(self.settings_before)

    def test_bad_settings_are_refused(self):
        for change in ({"tickets": 0}, {"tickets": 11}, {"ride_weekday": 7}, {"departure_time": "03:00"},
                       {"departure_time": "9:00"}, {"start_station": "臺北"},
                       {"end_station": self.settings_before["start_station"]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                book_hsr.check_settings({**self.settings_before, **change})

    def test_no_settings_file_means_none(self):
        self.assertIsNone(book_hsr.read_settings_file())

    def test_saved_settings_come_back_the_same(self):
        chosen = {"start_station": "台北", "end_station": "左營", "ride_weekday": 4,
                  "departure_time": "18:30", "tickets": 2}
        book_hsr.write_settings_file(chosen)
        self.assertEqual(book_hsr.read_settings_file(), chosen)

    def test_a_broken_file_is_refused(self):
        with open(book_hsr.SETTINGS_FILE, "w", encoding="utf-8") as file:
            file.write("[route]\ntickets = two\n")
        with self.assertRaises(ValueError):
            book_hsr.read_settings_file()

    def test_bad_settings_are_not_applied(self):
        with self.assertRaises(ValueError):
            book_hsr.apply_settings({**self.settings_before, "tickets": 99})
        self.assertEqual(book_hsr.current_settings(), self.settings_before)


class PassengerTest(BookHsrTestCase):
    def test_nothing_saved_means_empty_values(self):
        self.assertEqual(book_hsr.read_passenger(), {"id_number": "", "phone": "", "email": ""})

    def test_saved_details_come_back_the_same(self):
        details = {"id_number": "A123456789", "phone": "0912345678", "email": "someone@example.com"}
        book_hsr.write_passenger(details)
        self.assertEqual(book_hsr.read_passenger(), details)

    def test_details_can_be_left_empty(self):
        book_hsr.write_passenger({"id_number": "", "phone": "0912345678", "email": ""})
        self.assertEqual(book_hsr.read_passenger(), {"id_number": "", "phone": "0912345678", "email": ""})


class OwnBrowserTest(BookHsrTestCase):
    def test_the_booking_page_is_handed_to_the_default_browser(self):
        with mock.patch("webbrowser.open", return_value=True) as browser:
            self.assertTrue(book_hsr.open_in_own_browser(date(2026, 12, 5), show_cheat_sheet=False))
        browser.assert_called_once_with(book_hsr.BOOKING_URL, new=2)

    def test_passenger_details_are_not_written_to_the_log(self):
        book_hsr.write_passenger({"id_number": "A123456789", "phone": "0912345678", "email": "someone@example.com"})
        with mock.patch("webbrowser.open", return_value=True), self.assertLogs("book_hsr", level="INFO") as logs:
            book_hsr.open_in_own_browser(date(2026, 12, 5), show_cheat_sheet=False)
        written = "\n".join(logs.output)
        for secret in ("A123456789", "0912345678", "someone@example.com"):
            self.assertNotIn(secret, written)

    def test_a_browser_that_cannot_be_started_is_reported(self):
        with mock.patch("webbrowser.open", return_value=False), self.assertLogs("book_hsr", level="ERROR"):
            book_hsr.open_in_own_browser(date(2026, 12, 5), show_cheat_sheet=False)


class PickTrainTest(unittest.TestCase):
    def trains(self, *departures):
        return [{"number": str(600 + index), "departure": departure} for index, departure in enumerate(departures)]

    def test_the_first_train_at_or_after_the_wanted_time(self):
        trains = self.trains("08:46", "09:00", "09:21")
        self.assertEqual(book_hsr.pick_train(trains, "09:00")["departure"], "09:00")
        self.assertEqual(book_hsr.pick_train(trains, "09:01")["departure"], "09:21")

    def test_no_train_late_enough(self):
        self.assertIsNone(book_hsr.pick_train(self.trains("08:46", "09:00"), "10:00"))

    def test_trains_without_a_readable_time_are_skipped(self):
        self.assertEqual(book_hsr.pick_train(self.trains("", "abc", "09:21"), "09:00")["departure"], "09:21")
        self.assertIsNone(book_hsr.pick_train(self.trains("", None), "09:00"))


class HideIdNumbersTest(unittest.TestCase):
    def test_id_numbers_are_hidden(self):
        hidden = book_hsr.hide_id_numbers("身分證字號 A123456789 格式錯誤")
        self.assertNotIn("A123456789", hidden)

    def test_ordinary_text_is_left_alone(self):
        text = "2026/12/05 南港 09:00 車次 609"
        self.assertEqual(book_hsr.hide_id_numbers(text), text)


class SettingsWindowTest(unittest.TestCase):
    def test_what_the_window_offers_is_what_the_site_offers(self):
        self.assertEqual(len(book_hsr.STATIONS), 12)
        self.assertEqual(len(book_hsr.TIMES), 40)  # the site's list on 2026/12/02, without "請選擇..."
        self.assertEqual(book_hsr.TIMES[:3], ["00:00", "00:30", "05:00"])
        self.assertEqual(book_hsr.TIMES[-1], "23:30")

    def test_date_text(self):
        self.assertEqual(settings_window.day_text(date(2026, 12, 5)), "12/05（週六）")

    def test_good_and_empty_passenger_details_are_accepted(self):
        for details in ({"id_number": "A123456789", "phone": "0912345678", "email": "a@b.tw"},
                        {"id_number": "", "phone": "", "email": ""}):
            self.assertIsNone(settings_window.passenger_problem(details))

    def test_mistyped_passenger_details_are_explained(self):
        good = {"id_number": "A123456789", "phone": "0912345678", "email": "a@b.tw"}
        for change in ({"id_number": "A12345678"}, {"id_number": "1234567890"}, {"phone": "912345678"},
                       {"phone": "0912-345-678"}, {"email": "a.b.tw"}, {"email": "a@b"}):
            with self.subTest(change=change):
                self.assertIsInstance(settings_window.passenger_problem({**good, **change}), str)


if __name__ == "__main__":
    unittest.main()
