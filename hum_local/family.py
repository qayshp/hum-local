"""Local HE1 assignments for future coaching. No device settings or history imports."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re

from .family_status import CAPTURE_ALIAS, roster_targets
from .transport import handle_alias


FORMAT = "hum-local-family-v1"


def serial_fingerprint(serial):
    """A second check on this computer, never a key for merging two handles."""
    value = serial.strip() if serial else ""
    letters = "".join(c for c in value.casefold() if c.isalnum())
    if (not value.isprintable() or len(set(letters)) < 2
            or letters in {"unknown", "none", "null", "na", "unset", "undefined"}):
        raise ValueError("No usable serial. Try again or use the ordinary coach without a family assignment.")
    return sha256(b"HE1\0" + value.encode("utf-8")).hexdigest()


def _read(path):
    if path.is_symlink():
        raise ValueError("Use an ordinary file for the family roster.")
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


class Family:
    """A dedicated directory with a timeline-compatible roster and per-handle captures."""

    def __init__(self, directory: Path):
        self.captures = directory / "captures"
        self.path = directory / "roster.json"
        self.original = _read(self.path)
        document = (json.loads(self.original) if self.original is not None
                    else {"format": FORMAT, "people": []})
        if not isinstance(document, dict) or document.get("format") != FORMAT:
            raise ValueError("Choose a new folder or an existing Family Coach folder.")
        roster_targets(document)
        self.document = document
        self.people = {person["id"]: person for person in document["people"]}
        self.brushes = {}
        self.serials = set()
        for person, entry in self.people.items():
            for handle in entry["handles"]:
                digest = handle.get("serial_sha256")
                if (not CAPTURE_ALIAS.fullmatch(handle["id"]) or "bluetooth_id" in handle
                        or handle.get("model_code") != 6 or not isinstance(digest, str)
                        or not re.fullmatch("[0-9a-f]{64}", digest) or digest in self.serials):
                    raise ValueError("Invalid or conflicting brush identities in the family roster.")
                self.brushes[handle["id"]] = (person, digest)
                self.serials.add(digest)

    def person_for(self, identifier):
        return self.brushes.get(handle_alias(identifier), (None, None))[0]

    def check_new(self, identifier, report):
        errors = report.get("errors", {})
        if (report.get("identifier") != identifier or {"connection", "disconnect"} & errors.keys()
                or "disconnected" in errors.values()):
            raise ValueError("Could not finish checking this brush. Wake it, scan again and retry.")
        if report.get("model_code") != 6 or (report.get("versions") or {}).get("mode") != "normal":
            raise ValueError("Add brush requires an HE1 running normal firmware. Wake it and scan again.")
        alias = handle_alias(identifier)
        if alias in self.brushes:
            raise ValueError("Already added. Use Connect for the assigned person.")
        if (self.captures / alias).exists():
            raise ValueError("Existing captures for this brush. Check the original roster before assigning it.")
        digest = serial_fingerprint(report.get("serial"))
        if digest in self.serials:
            raise ValueError("Serial already registered under another Bluetooth ID. Check the brush and roster.")
        return {"id": alias, "model_code": 6, "serial_sha256": digest}

    def verify(self, identifier, serial):
        registered = self.brushes.get(handle_alias(identifier))
        if not registered or serial_fingerprint(serial) != registered[1]:
            raise ValueError("Brush identity changed. Check the selected brush and roster, then scan again.")
        self._check_unchanged()
        return registered[0]

    def _check_unchanged(self):
        if _read(self.path) != self.original:
            raise ValueError("Family roster changed. Find brushes again before continuing.")

    def add(self, identifier, report, person):
        """Commit one confirmed addition, preserving any earlier assignments."""
        handle = self.check_new(identifier, report)
        person = person.strip()
        if not person or not person.isprintable() or len(person) > 60:
            raise ValueError("Enter a person label of 1–60 printable characters.")
        if person not in self.people and any(p.casefold() == person.casefold() for p in self.people):
            raise ValueError("Choose the existing spelling for this person.")
        people = dict(self.people)
        entry = people.get(person, {"id": person, "handles": []})
        people[person] = {**entry, "handles": [*entry["handles"], handle]}
        updated = {**self.document, "people": list(people.values())}
        data = (json.dumps(updated, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # The exclusive staging file also serializes two open Family Coach windows.
        pending = self.path.with_suffix(".pending")
        try:
            fd = os.open(pending, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise ValueError("A roster save is pending. Check the family folder before retrying.") from exc
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            self._check_unchanged()
            pending.replace(self.path)
        except BaseException:
            pending.unlink(missing_ok=True)
            raise
        self.original, self.document, self.people = data, updated, people
        self.brushes[handle["id"]] = (person, handle["serial_sha256"])
        self.serials.add(handle["serial_sha256"])
