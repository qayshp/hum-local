"""Exercise a restricted dashboard without putting a household file on the reader."""

from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from .scoped_dashboard import decode
from .sync_lab import Client, PERSON, SECOND_PERSON, _check, _encode, _fields
from .sync_peer import REVIEW, read_line, write_line
from .sync_permissions import ScopedRelay, populate, query, read


@contextmanager
def household():
    """Stand up the synthetic relay. B's fixture journal stays on the operator's host."""
    with TemporaryDirectory(prefix="hum-scope-") as folder:
        root = Path(folder)
        with (ScopedRelay(root / "history", {}, root / "policy", create=True) as relay,
              Client(root / "a", "A") as a, Client(root / "b", "B") as b):
            ids = populate(relay, a, b)
            yield relay, a, ids


def _report(payload):
    data = decode(payload)
    return dict(digest=sha256(_encode(payload)).hexdigest(), people=len(data.people),
                brushes=len(data.brushes), sessions=len(data.records),
                measured=sum(bool(r.times) for r in data.records))


def _inspect(window, data):
    """Exercise controls and leave details open to check that refresh destroys them."""
    pane = window.pane
    if data is None:
        _check(pane is None and not window.detail and not window.body.winfo_children(),
               "Revoked window retained history")
        return
    _check(list(pane.buttons) == ["Sessions"] and pane.records == data.records
           and len(pane.person["values"]) == 1 + len(data.people)
           and len(pane.brush["values"]) == 1 + len(data.brushes)
           and pane.metrics[0][0]["text"] == str(len(data.records)), "Unexpected dashboard")
    if not data.records:
        _check(pane.open.instate(["disabled"]) and not pane.by_person.get_children()
               and not pane.weekly.get_children() and not window.detail, "Empty view retained data")
        return
    for combo in (pane.person, pane.brush, pane.period):
        combo.current(1)
        combo.event_generate("<<ComboboxSelected>>")
    pane.tabs.select(2)
    pane.open.invoke()
    details = window.detail.get("1.0", "end")
    _check(pane.records == data.records and "16.00 s" in details and "Coverage 8.0%" in details
           and "0.00 s" in details and "0.50 s" not in details, "Unexpected details")


def receive(message, reader, writer):
    """Request fresh encrypted projections. No writable client, journal or export route."""
    _fields(message, "action key gui")
    key = message["key"].encode("ascii")
    _check(type(message["gui"]) is bool, "Expected GUI selection")
    window = root = None
    errors = []

    def exchange(phone, token):
        write_line(writer, dict(query=token.decode("ascii")))
        result = read_line(reader)
        if result == {"denied": True}:
            raise PermissionError("Unavailable")
        _fields(result, "reply")
        return result["reply"].encode("ascii")

    def fetch():
        nonlocal payload
        payload = query(exchange, "B", key, "dashboard")
        return decode(payload)

    try:
        if message["gui"]:
            import tkinter as tk
            from .scoped_view import ScopedViewer
            root = tk.Tk()
            root.report_callback_exception = lambda *_: errors.append(True)
        while True:
            payload = None
            if root is not None:
                if window is None:
                    window = ScopedViewer(root, fetch)
                else:
                    window.refresh_button.invoke()
                root.update()
                _inspect(window, decode(payload) if payload is not None else None)
                root.update()
                _check(not errors, "Tk callback failure")
            else:
                try:
                    fetch()
                except PermissionError:
                    pass
            write_line(writer, _report(payload) if payload is not None else {"unavailable": True})
            request = read_line(reader)
            if request == {"action": "end"}:
                write_line(writer, {"status": "ended"})
                return
            _check(request == {"action": "refresh"}, "Expected refresh")
    finally:
        if root is not None:
            root.destroy()


def trial(connect, *, gui=False):
    """Compare permitted snapshots while the other client changes the assignment."""
    with household() as (relay, a, ids), connect() as send:
        key = relay.keys["B"]
        relay.restrict("B", {SECOND_PERSON})
        sessions = a.snapshot()["sessions"]
        scored = sessions[ids[16000]]
        receipt = scored["receipts"][0]
        counts = []

        def check(action, *, visible, **options):
            # The full reader observes both sessions, even while B sees neither.
            full = decode(read(a, relay, relay.keys["A"], "dashboard"))
            _check(sorted(r.duration_ms for r in full.records) == [500, 16000], "Full view changed")
            owners = {r.key: r.person for r in full.records}
            first = sessions[ids[500]]["person"]
            _check(owners == {ids[500]: first, ids[16000]: scored["person"] if visible else first},
                   "Full reader lost the assignment")
            allowed = read(a, relay, relay.keys["A"], "dashboard", profile=SECOND_PERSON)
            rows = decode(allowed).records
            _check([r.key for r in rows] == ([ids[16000]] if visible else []), "Wrong profile")
            if visible:
                _check(rows[0].coverage == 8 and sorted(rows[0].times.values()) == [0] * 14 + [2500, 3500],
                       "Wrong surface data")
            request = send(action=action, **options)
            _fields(request, "query")
            reply = relay.query("B", request["query"].encode("ascii"))
            observed = send(reply=reply.decode("ascii"))
            _check(observed == _report(allowed), "Reader received unexpected data")
            counts.append(len(rows))

        check("restricted", key=key.decode("ascii"), gui=gui, visible=True)
        edit = a.assign(receipt, sessions[ids[500]]["person"], REVIEW)
        a.sync(relay, relay.keys["A"])
        check("refresh", visible=False)
        a.assign(receipt, scored["person"], REVIEW, replaces=[edit])
        a.sync(relay, relay.keys["A"])
        check("refresh", visible=True)
        relay.revoke("B")
        last = send(action="refresh")
        _fields(last, "query")
        try:
            relay.query("B", last["query"].encode("ascii"))
        except PermissionError:
            _check(send(denied=True) == {"unavailable": True}, "Window retained data")
        else:
            raise ValueError("Revoked read succeeded")
        _check(send(action="end") == {"status": "ended"}, "Reader failed to close")
    return dict(gui=gui, full_sessions=2, visible=counts, revoked=True, coverage=8, surfaces=16)


def demo():
    """Interactive, same-process example for an operator with a display."""
    import tkinter as tk
    from .scoped_view import ScopedViewer

    with household() as (relay, _, _):
        key = relay.keys["B"]
        root = tk.Tk()
        panel = tk.Frame(root)
        panel.pack(side="bottom", pady=6)
        viewer = ScopedViewer(root, lambda: decode(query(relay.query, "B", key, "dashboard")))

        def limit(profile):
            relay.restrict("B", {profile})
            for button in choices:
                button.configure(state="disabled")
            viewer.refresh()

        def revoke():
            relay.revoke("B")
            for button in (*choices, stop):
                button.configure(state="disabled")
            viewer.refresh()

        tk.Label(panel, text="Synthetic operator controls").pack(side="left")
        choices = [tk.Button(panel, text=label, command=lambda p=p: limit(p))
                   for p, label in ((PERSON, "Keep 0.5 s only"), (SECOND_PERSON, "Keep 16 s only"))]
        stop = tk.Button(panel, text="Revoke access", command=revoke)
        for button in (*choices, stop):
            button.pack(side="left", padx=4)
        root.mainloop()


if __name__ == "__main__":
    demo()
