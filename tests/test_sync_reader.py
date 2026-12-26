from contextlib import contextmanager
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import cryptography
except ImportError as exc:
    raise SkipTest("Install the optional recovery-drill extra") from exc

from hum_local import sync_reader, sync_trial
from hum_local.sync_lab import SECOND_PERSON
from hum_local.sync_peer import write_line
from hum_local.sync_permissions import query


class ReaderTests(TestCase):
    def test_reader_sees_only_one_profile_and_never_receives_household_state(self):
        messages = []

        @contextmanager
        def connect():
            with sync_trial.channel() as send:
                def track(**request):
                    messages.append(set(request))
                    return send(**request)
                yield track

        report = sync_reader.trial(connect)
        self.assertEqual(report, dict(gui=False, visible=[1, 0, 1], full_sessions=2,
                                      coverage=8, surfaces=16, revoked=True))
        self.assertEqual(messages, [{"action", "key", "gui"}, {"reply"}, {"action"}, {"reply"},
                                    {"action"}, {"reply"}, {"action"}, {"denied"}, {"action"}])
        for field in ("key", "query", "reply", "token", "records", "archive"):
            self.assertNotIn(f'"{field}"', json.dumps(report))

    def test_read_only_request_refuses_replayed_broader_reply(self):
        with sync_reader.household() as (relay, _, _):
            old = []
            key = relay.keys["B"]

            def save(phone, token):
                old.append(relay.query(phone, token))
                return old[-1]

            self.assertEqual(len(query(save, "B", key, "dashboard")["records"]), 2)
            relay.restrict("B", {SECOND_PERSON})
            with self.assertRaisesRegex(ValueError, "Unrelated response"):
                query(lambda *_: old[0], "B", key, "dashboard")
            self.assertEqual(len(query(relay.query, "B", key, "dashboard")["records"]), 1)

    def test_worker_cannot_switch_to_recovery_or_request_a_path(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, HUM_SYNC_TMP=tmp), \
                patch.object(sync_trial, "gettempdir", return_value=tmp):
            for request in (dict(action="open", path="database"),
                            dict(action="restricted", key="bad", gui=False, archive="data")):
                source = BytesIO()
                write_line(source, request)
                source.seek(0)
                with self.assertRaises(ValueError):
                    sync_trial.serve(source, BytesIO())
                self.assertEqual(list(Path(tmp).iterdir()), [])
