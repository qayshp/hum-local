import csv
from dataclasses import replace
from email.message import EmailMessage
from email import policy
from io import StringIO
import mailbox
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from hum_local.weekly_email import FIELDS, WeeklyRecap, read_recaps, read_recaps_csv, write_recaps_csv


SUBJECT = "Your results are in! Let's see how you did"
BODY = ("Week of 9/1/2024 - 9/8/2024 81 % average coverage 2:07 average duration (mins) "
        "23 smile points earned 1.4 average frequency (per day) 8 offline brushings 2 brushing activities")
EXPECTED = WeeklyRecap("2024-09-01", "2024-09-08", 81, 127, 1.4, 23, 8, 2,
                       "<fixture@example.invalid>", "2024-09-09T11:15:00-04:00")


def message(body=BODY, subtype="plain", subject=SUBJECT):
    mail = EmailMessage(policy=policy.default)
    mail["Subject"] = subject
    mail["From"] = "Fictional Sender <test@example.invalid>"
    mail["To"] = "Fictional Recipient <recipient@example.invalid>"
    mail["Date"] = "Mon, 09 Sep 2024 11:15:00 -0400"
    mail["Message-ID"] = EXPECTED.message_id
    mail.set_content(body, subtype=subtype)
    return mail


class WeeklyEmailTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.csv = self.root / "fictional-weekly.csv"

    def eml(self, mail):
        path = self.root / "fictional.eml"
        path.write_bytes(mail.as_bytes(policy=policy.SMTP))
        return path

    def text_csv(self, rows):
        with self.csv.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows(rows)
        return self.csv

    def test_html_only_with_periods_preheader_and_remote_images(self):
        section = BODY.replace("- 9/8/2024 ", "&ndash; 9/8/2024 . <span>.</span> ")
        section = section.replace("81 %", "<b>81</b>&nbsp;%").replace("1.4", "<i>1.4</i>")
        html = ('<html><head><style>.test {color: blue}</style></head><body>'
                '<div>' + "&zwnj;&nbsp;" * 800 + '</div><img src="https://example.invalid/banner">'
                + section + '<img src="https://example.invalid/stat" alt="8"></body></html>')
        with patch("socket.socket", side_effect=AssertionError("mail parser used the network")):
            self.assertEqual(read_recaps(self.eml(message(html, "html", "Fwd: " + SUBJECT.replace("'", "’")))), [EXPECTED])

    def test_nested_html_plain_duplicate_and_unrelated_attachment(self):
        mail = message()
        mail.add_alternative("<body><p>" + BODY + "</p></body>", subtype="html")
        mail.add_attachment(message(BODY.replace("23 smile", "999 smile")))
        self.assertEqual(read_recaps(self.eml(mail)), [EXPECTED])
        # An attachment cannot supply an otherwise missing report.
        mail = message("See attachment.")
        mail.add_attachment(message())
        with self.assertRaisesRegex(ValueError, "six labeled"):
            read_recaps(self.eml(mail))

    def test_mailbox_skips_unrelated_and_preserves_overlapping_weeks(self):
        path = self.root / "fictional.mbox"
        box = mailbox.mbox(path)
        try:
            box.add(message(subject="Other weekly news"))
            box.add(message())
            second = message(BODY.replace("1.4 average frequency", "0.0 average frequency"))
            second.replace_header("Message-ID", "<second@example.invalid>")
            box.add(second)
        finally:
            box.close()
        self.assertEqual(read_recaps(path), [EXPECTED, replace(EXPECTED, average_frequency_per_day=0,
                                                              message_id="<second@example.invalid>")])
        with self.assertRaisesRegex(ValueError, "subject"):
            read_recaps(self.eml(message(subject="Other weekly news")))
        with self.assertRaises(ValueError):
            read_recaps(self.root / "missing.mbox")
        self.assertFalse((self.root / "missing.mbox").exists())

    def test_malformed_matched_email_is_reported_with_source(self):
        for body in (BODY.replace("81 %", "101 %"), BODY.replace("2:07", "2:75"), BODY.replace("9/1/2024", "9/9/2024"),
                     BODY.replace("9/1/2024", "2/32/2024"), BODY.replace("smile points earned", "points"),
                     '<img src="https://example.invalid/scoreboard">'):
            with self.subTest(body=body):
                with self.assertRaisesRegex(ValueError, "fictional.eml"):
                    read_recaps(self.eml(message(body, "html")))
        conflict = message()
        conflict.add_alternative(BODY.replace("23 smile", "24 smile"), subtype="html")
        with self.assertRaisesRegex(ValueError, "consistent"):
            read_recaps(self.eml(conflict))
        box = mailbox.mbox(self.root / "invalid.mbox")
        try:
            box.add(message(subject="Unrelated"))
            box.add(message("See online"))
        finally:
            box.close()
        with self.assertRaisesRegex(ValueError, "invalid.mbox, message 2"):
            read_recaps(self.root / "invalid.mbox")

    def test_csv_with_and_without_mail_provenance_and_validation(self):
        buffer = StringIO(newline="")
        write_recaps_csv([EXPECTED], buffer)
        self.csv.write_text(buffer.getvalue(), encoding="utf-8")
        self.assertEqual(read_recaps_csv(self.csv), [EXPECTED])
        self.assertNotIn("Fictional Recipient", buffer.getvalue())
        data = next(csv.DictReader(StringIO(buffer.getvalue())))
        only_metrics = FIELDS[:-2]
        self.assertEqual(read_recaps_csv(self.text_csv([only_metrics, [data[k] for k in only_metrics]])),
                         [replace(EXPECTED, message_id="", message_date="")])
        for column, value in [("week_start", "20241304"), ("week_end", "2020-01-01"), ("average_coverage_percent", "120"),
                              ("average_duration_seconds", "-1"), ("smile_points", "1.5"), ("offline_brushings", "x"),
                              ("brushing_activities", "-2"), ("average_frequency_per_day", "nan"),
                              ("message_id", "=not-an-id"), ("message_date", "not-a-date")]:
            with self.subTest(column=column):
                values = {**data, column: value}
                with self.assertRaisesRegex(ValueError, "line 2"):
                    read_recaps_csv(self.text_csv([FIELDS, [values[k] for k in FIELDS]]))
        with self.assertRaisesRegex(ValueError, "columns"):
            read_recaps_csv(self.text_csv([[*FIELDS, "extra"]]))
        with self.assertRaisesRegex(ValueError, "columns"):
            read_recaps_csv(self.text_csv([[*FIELDS, "message_id"]]))

    def test_small_decimal_remains_valid_fixed_point_on_csv_round_trip(self):
        row = replace(EXPECTED, average_coverage_percent=0.0000014, average_frequency_per_day=0.0000001)
        with self.csv.open("w", encoding="utf-8", newline="") as stream:
            write_recaps_csv([row], stream)
        self.assertIn("0.0000001", self.csv.read_text(encoding="utf-8"))
        self.assertEqual(read_recaps_csv(self.csv), [row])
