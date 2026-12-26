"""Rebuild a local history from immutable imports and explicit review decisions."""

from base64 import b64decode
from collections import defaultdict
import json
from uuid import UUID, uuid4

from .consolidation_inputs import frame_omission, parse_input
from .iphone_coach_history import HE1_MODEL_CODE
from .shared_history import resolve_attribution, validate_review
from .shared_manifest import object_ref, validate_ref, verify_objects
from .stored_file import decode_stored_file


def _text(value):
    if type(value) is not str or not value.strip():
        raise ValueError("Expected nonblank text")
    return value


def _fields(row, names):
    if type(row) is not dict or set(row) != set(names.split()):
        raise ValueError("Unexpected consolidated record fields")


def _uuid(value):
    parsed = UUID(_text(value))
    if str(parsed) != value or parsed.version != 4:
        raise ValueError("Expected a canonical UUIDv4")
    return value


def _key(*parts):
    # Hash a typed array so delimiters in caller-provided aliases are harmless.
    return object_ref(json.dumps(parts, separators=(",", ":")).encode())["sha256"]


def source_key(source):
    _fields(source, "kind installation handle object")
    validate_ref(source["object"])
    if source["kind"] == "frame":
        _text(source["handle"])
    elif source["kind"] not in ("coach", "recovered") or source["handle"] is not None:
        raise ValueError("Only standalone frames take a local handle alias")
    return _key(source["kind"], _text(source["installation"]), source["handle"],
                source["object"]["sha256"])


class _Projection:
    def __init__(self, registry, extend):
        self.registry = registry
        self.extend = extend
        self.used = set()
        self.people = {}
        self.brushes = {}
        self.receipts = {}
        self.observations = {}
        self.recovered = {}
        self.sources = {}

    def identity(self, *parts):
        key = _key(*parts)
        self.used.add(key)
        if key not in self.registry:
            if not self.extend:
                raise ValueError("Missing identity in consolidated history")
            self.registry[key] = str(uuid4())
        return self.registry[key]

    def ingest(self, source_id, source, raw):
        kind, installation = source["kind"], source["installation"]
        doc = parse_input(raw, kind)
        warnings = list(doc.get("warnings", []))
        summary = self.sources[source_id] = dict(**source, version=doc.get("version"),
                                                warnings=warnings, defaults=[])
        if kind == "recovered":
            # A Realm row number has meaning only in its original export.
            summary["upstream_sha256"] = doc["source_sha256"]
            for row in doc["records"]:
                key = self.identity("recovered", installation, doc["source_sha256"], row["realm_row"])
                self.recovered.setdefault(key, {})[source_id] = row
            return

        def brush(local):
            local = local.lower() if kind == "coach" else local
            key = self.identity("brush", kind, installation, local)
            self.brushes.setdefault(key, dict(kind=kind, installation=installation,
                                              local_id=local, names={}, models={}))
            return key

        def person(row):
            if row.get("person_id") is not None:
                return self.identity("person", installation, row["person_id"].lower())
            return None

        for row in doc.get("people", []):
            local = row["id"].lower()
            key = self.identity("person", installation, local)
            entry = self.people.setdefault(key, dict(installation=installation, local_id=local, names={}))
            entry["names"][source_id] = row["name"]
        for row in doc.get("brush_assignments", []):
            summary["defaults"].append(dict(brush=brush(row["brush_id"]), person=person(row)))
        for row in doc.get("observations", []):
            alias = brush(row["brush_id"])
            key = self.identity("observation", alias, row["id"].lower())
            self.observations.setdefault(key, {})[source_id] = dict(
                brush=alias, person=person(row), original=row)

        rows = doc["recordings"] if kind == "coach" else [{"brush_id": source["handle"]}]
        for row in rows:
            alias = brush(row["brush_id"])
            handle = self.brushes[alias]
            if "brush_name" in row:
                handle["names"][source_id] = row["brush_name"]
            model = row.get("brush_model_code")
            if model is not None and handle["models"].setdefault(source_id, model) != model:
                raise ValueError("Conflicting models for one brush in a single export")
            data = raw if kind == "frame" else b64decode(row["frame_base64"], validate=True)
            ref = object_ref(data)
            digest = ref["sha256"]
            key = self.identity("receipt", alias, digest)
            if key not in self.receipts:
                omitted = frame_omission(data)
                entry = dict(brush=alias, frame=ref, omission=omitted, evidence={})
                if not omitted:
                    frame = decode_stored_file(data)
                    entry.update(recording=self.identity("recording", alias, digest),
                                 session=self.identity("session", alias, digest),
                                 device_seconds=frame.timestamp_seconds, motor_ms=frame.active_time_ms)
                self.receipts[key] = entry
            entry = self.receipts[key]
            if entry["omission"]:
                warnings.append(entry["omission"])
            # parse_input already verified the envelope against these exact bytes.
            report = None
            if row.get("checkup") is not None:
                report = json.loads(b64decode(row["checkup"]["report"], validate=True))
            entry["evidence"][source_id] = dict(person=person(row), score=report,
                                                saved_at_unix_s=row.get("saved_at_unix_s"),
                                                pending_count=row.get("pending_count"))

    def reviewed(self, events, representatives):
        # Direct the matched alias to the explicitly chosen surviving alias.
        # Earlier session IDs remain available through the individual receipts.
        groups = {key: key for key in self.brushes}
        known = set(self.registry.values())
        corrections = {}
        for event in events:
            if not isinstance(event, dict) or _uuid(event.get("id")) in known:
                raise ValueError("Invalid or duplicate decision")
            known.add(event["id"])
            validate_review(event.get("review"))
            if event.get("kind") == "match":
                _fields(event, "id kind review alias target")
                alias, target = _text(event["alias"]), _text(event["target"])
                if alias == target or groups.get(alias) != alias or groups.get(target) != target:
                    raise ValueError("Select two different current brush groups")
                for key, group in groups.items():
                    if group == alias:
                        groups[key] = target
            elif event.get("kind") == "assign":
                _fields(event, "id kind review receipt person replaces")
                receipt = self.receipts.get(_text(event["receipt"]))
                if not receipt or receipt["omission"]:
                    raise ValueError("Assignment needs a recognized recording")
                if event["person"] is not None and _text(event["person"]) not in self.people:
                    raise ValueError("Unknown person")
                parents = event["replaces"]
                if (type(parents) is not list or any(_text(p) not in corrections for p in parents)
                        or len(set(parents)) != len(parents)):
                    raise ValueError("Expected distinct prior decisions")
                for parent in parents:
                    other = self.receipts[corrections[parent]["receipt"]]
                    if (groups[receipt["brush"]] != groups[other["brush"]]
                            or receipt["frame"] != other["frame"]):
                        raise ValueError("Cannot supersede a decision on another recording")
                corrections[event["id"]] = event
            else:
                raise ValueError("Unknown decision type")

        models = defaultdict(set)
        for alias, info in self.brushes.items():
            info["group"] = groups[alias]
            models[groups[alias]].update(info["models"].values())
        for row in self.receipts.values():
            if any(e["score"] is not None for e in row["evidence"].values()):
                # A verified score requires HE1 even when the exporter omitted
                # its optional model field. Keep the source field absent.
                models[groups[row["brush"]]].add(HE1_MODEL_CODE)
        if any(len(values) > 1 for values in models.values()):
            raise ValueError("Conflicting explicit brush model codes require review")

        by_frame = defaultdict(list)
        for key, row in self.receipts.items():
            if not row["omission"]:
                by_frame[groups[row["brush"]], row["frame"]["sha256"]].append(key)
        by_receipt = defaultdict(list)
        for event in corrections.values():
            by_receipt[event["receipt"]].append(event)
        sessions = {}
        possible = defaultdict(list)
        chosen = {}
        for (group, digest), members in by_frame.items():
            # Keep the established session even if the target later sends a
            # frame seen only on its other alias when the link was confirmed.
            members.sort(key=lambda k: (self.receipts[k]["brush"] != group, k))
            slot = _key(group, digest)
            representative = representatives.get(slot, members[0])
            if representative not in members:
                raise ValueError("Session representative must be a member receipt")
            chosen[slot] = representative
            first = self.receipts[representative]
            choices, edits, scores = set(), [], {}
            for key in members:
                edits.extend(by_receipt[key])
                for sid, evidence in self.receipts[key]["evidence"].items():
                    if evidence["person"] is not None:
                        choices.add(evidence["person"])
                    score = evidence["score"]
                    if score is not None:
                        signature = json.dumps(score, sort_keys=True, separators=(",", ":"))
                        claim = scores.setdefault(signature, dict(report=score, inputs=[]))
                        claim["inputs"].append(dict(receipt=key, source=sid))
            state, owner = resolve_attribution(choices, edits)
            sessions[first["session"]] = dict(
                recording=first["recording"], handle=group, sha256=digest, receipts=members,
                device_seconds=first["device_seconds"], motor_ms=first["motor_ms"],
                attribution=state, person=owner, scores=list(scores.values()))
            possible[digest].append(first["session"])
        if self.extend:
            representatives.clear()
            representatives.update(chosen)
        elif representatives != chosen:
            raise ValueError("Unexpected or missing session representative")
        return dict(sources=self.sources, people=self.people, brushes=self.brushes,
                    observations=self.observations, recovered=self.recovered, receipts=self.receipts,
                    sessions=sessions, decisions={event["id"]: event for event in events},
                    candidates={k: v for k, v in possible.items() if len(v) > 1})


def project(state, objects, *, extend=False):
    """Verify the whole input set. Only a fresh import can allocate missing IDs."""
    _fields(state, "sources identities decisions representatives")
    sources, registry = state["sources"], state["identities"]
    if (type(sources) is not dict or type(registry) is not dict
            or type(state["decisions"]) is not list or type(state["representatives"]) is not dict
            or len({_uuid(value) for value in registry.values()}) != len(registry)):
        raise ValueError("Invalid consolidated state")
    for key, source in sources.items():
        if source_key(source) != key:
            raise ValueError("Source identity mismatch")
    verify_objects((row["object"] for row in sources.values()), objects)
    result = _Projection(registry, extend)
    for key, source in sorted(sources.items()):
        result.ingest(key, source, objects[source["object"]["sha256"]])
    if result.used != registry.keys():
        raise ValueError("Unreferenced identity")
    return result.reviewed(state["decisions"], state["representatives"])
