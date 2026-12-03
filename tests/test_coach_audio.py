from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import wave

from hum_local.coach_audio import COMPLETE_PROMPT, SOUNDS, WindowsSpeech


UPPER_RIGHT = "Brush your upper right."
LOWER_LEFT = "Brush your lower left."


class WindowsSpeechTests(TestCase):
    def setUp(self):
        self.child = Mock()
        self.child.poll.return_value = None
        self.render = self.enterContext(patch("hum_local.coach_audio._render", return_value=self.child))
        self.play = Mock()
        player = SimpleNamespace(PlaySound=self.play, SND_FILENAME=1, SND_ASYNC=2, SND_NODEFAULT=4)
        self.enterContext(patch("hum_local.coach_audio.winsound", player))
        self.speech = WindowsSpeech()
        self.addCleanup(self.speech.close)

    def directory(self):
        return Path(self.render.call_args.args[0])

    def complete_render(self):
        for name in SOUNDS.values():
            with wave.open(str(self.directory() / name), "wb") as stream:
                stream.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
                stream.writeframes(b"\x00\x00")
        self.child.poll.return_value = 0
        self.assertIsNone(self.speech.poll())

    def test_preparation_is_lazy_and_latest_prompt_replaces_pending_and_playing(self):
        self.assertIsNone(self.speech.poll())
        self.render.assert_not_called()
        self.speech.start()
        self.speech.start()
        self.render.assert_called_once()
        self.speech.say(UPPER_RIGHT)
        self.speech.say(LOWER_LEFT)
        self.assertIsNone(self.speech.poll())
        self.play.assert_not_called()

        self.complete_render()
        self.play.assert_called_once_with(str(self.directory() / SOUNDS[LOWER_LEFT]), 7)
        self.speech.say(COMPLETE_PROMPT)
        self.assertEqual(self.play.call_count, 2)
        self.play.assert_called_with(str(self.directory() / SOUNDS[COMPLETE_PROMPT]), 7)
        self.speech.stop()
        self.speech.stop()
        self.assertEqual(self.play.call_count, 3)
        self.play.assert_called_with(None, 0)

    def test_stop_during_render_clears_pending_cue_but_keeps_prepared_sounds(self):
        self.speech.start()
        self.speech.say(COMPLETE_PROMPT)
        self.speech.stop()
        self.complete_render()
        self.play.assert_not_called()

        self.speech.start()
        self.render.assert_called_once()
        self.speech.say(UPPER_RIGHT)
        self.play.assert_called_once_with(str(self.directory() / SOUNDS[UPPER_RIGHT]), 7)

    def test_close_during_render_ends_child_and_removes_files_before_restart(self):
        self.speech.start()
        self.speech.say(COMPLETE_PROMPT)
        original = self.directory()
        self.speech.close()
        self.speech.close()
        self.child.kill.assert_called_once()
        self.child.wait.assert_called_once()
        self.assertFalse(original.exists())

        self.speech.start()
        new = self.directory()
        self.assertNotEqual(original, new)
        self.complete_render()
        self.play.assert_not_called()

    def test_bad_render_is_reported_once_and_start_can_retry(self):
        for exit_status in (1, 0):
            with self.subTest(exit_status=exit_status):
                self.child.poll.return_value = exit_status
                self.speech.start()
                old = self.directory()
                self.speech.say(COMPLETE_PROMPT)
                self.assertEqual(self.speech.poll(), "Windows could not prepare spoken prompts.")
                self.assertIsNone(self.speech.poll())
                self.assertFalse(old.exists())
                self.play.assert_not_called()

        self.speech.start()
        self.complete_render()
        self.play.assert_not_called()

    def test_startup_and_playback_failures_are_reported_without_the_underlying_error(self):
        self.render.side_effect = OSError("sensitive launch details")
        self.speech.start()
        self.assertEqual(self.speech.poll(), "Windows could not prepare spoken prompts.")
        self.assertFalse(self.directory().exists())

        self.render.side_effect = None
        self.speech.start()
        self.complete_render()
        self.play.side_effect = RuntimeError("sensitive device details")
        self.speech.say(UPPER_RIGHT)
        self.assertEqual(self.speech.poll(), "Windows could not play the spoken prompt.")
        self.assertIsNone(self.speech.poll())
        self.assertFalse(self.directory().exists())
