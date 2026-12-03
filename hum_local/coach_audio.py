"""Prepare and play the coach's optional spoken prompts on Windows."""

from base64 import b64encode
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import wave

try:
    import winsound
except ImportError:
    winsound = None

from .motor import QUADRANTS


COMPLETE_PROMPT = "Two minutes complete!"


def quadrant_prompt(area: str) -> str:
    return f"Brush your {area.lower()}."


SOUNDS = {text: f"cue-{number}.wav" for number, text in enumerate(
    (*map(quadrant_prompt, QUADRANTS), COMPLETE_PROMPT), start=1)}


def _render(directory):
    prompts = "\n".join("    '%s' = '%s'" % (name, text.replace("'", "''")) for text, name in SOUNDS.items())
    script = f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synthesizer = New-Object System.Speech.Synthesis.SpeechSynthesizer
$cues = @{{
{prompts}
}}
try {{
    foreach ($file in $cues.Keys) {{
        $path = [IO.Path]::Combine([Environment]::CurrentDirectory, $file)
        $synthesizer.SetOutputToWaveFile($path)
        $synthesizer.Speak($cues[$file])
        $synthesizer.SetOutputToNull()
    }}
}} finally {{
    $synthesizer.Dispose()
}}
"""
    command = b64encode(script.encode("utf-16-le")).decode("ascii")
    windows = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    powershell = windows / "System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.Popen(
        [powershell, "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
        cwd=directory, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


class WindowsSpeech:
    """Prepare the five sounds once and drive playback from the coach's UI thread."""

    def __init__(self):
        self._directory = None
        self._process = None
        self._ready = False
        self._playing = False
        self._pending = None
        self._failure = None

    def start(self) -> None:
        """Start preparing audio, or retry preparation after a failure."""
        if self._directory is not None:
            return
        self._failure = None
        if winsound is None:
            self._failure = "Spoken prompts require Windows audio."
            return
        try:
            self._directory = TemporaryDirectory(prefix="hum-coach-speech-", ignore_cleanup_errors=True)
            self._process = _render(self._directory.name)
        except OSError:
            self._fail("Windows could not prepare spoken prompts.")

    def say(self, text: str) -> None:
        """Replace a queued or playing cue with a prepared phrase."""
        if self._directory is None or text not in SOUNDS:
            return
        self._pending = text
        if self._ready:
            self._play_pending()

    def _play_pending(self) -> None:
        if self._pending is None:
            return
        text, self._pending = self._pending, None
        path = Path(self._directory.name) / SOUNDS[text]
        try:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            self._playing = True
        except RuntimeError:
            self._fail("Windows could not play the spoken prompt.")

    def stop(self) -> None:
        """Cancel the current and pending cue while keeping the prepared sounds."""
        self._pending = None
        if self._playing:
            self._playing = False
            try:
                winsound.PlaySound(None, 0)
            except RuntimeError:
                self._failure = "Windows could not stop the spoken prompt."

    def poll(self) -> str | None:
        """Check preparation without waiting and report each failure once."""
        if self._process is not None and (status := self._process.poll()) is not None:
            self._process = None
            try:
                if status != 0:
                    raise OSError("speech preparation failed")
                for name in SOUNDS.values():
                    with wave.open(str(Path(self._directory.name) / name), "rb") as cue:
                        if not cue.getnframes():
                            raise OSError("empty speech cue")
            except (OSError, EOFError, wave.Error):
                self._fail("Windows could not prepare spoken prompts.")
            else:
                self._ready = True
                self._play_pending()
        failure, self._failure = self._failure, None
        return failure

    def _clear_sounds(self) -> None:
        self._ready = False
        if self._directory is not None:
            self._directory.cleanup()
            self._directory = None

    def _fail(self, message: str) -> None:
        self.stop()
        self._clear_sounds()
        self._failure = message

    def close(self) -> None:
        """Stop sound, end any running preparation and remove the local files."""
        self.stop()
        if self._process is not None:
            if self._process.poll() is None:
                self._process.kill()
                self._process.wait()
            self._process = None
        self._clear_sounds()
        self._failure = None
