# Check a delayed dashboard on Windows

For [#16](https://github.com/qayshp/hum-local/issues/16), the earlier
[service checks](sync-service.md#integrated-restart-and-restricted-delivery)
changed the writer or assignment during rendering. This experiment holds a
valid encrypted reply **after** `Service.query` returns. At that point the
service has finished checking access.

The [control](../tests/test_sync_fresh_view.py) reproduced a stale read. At
revision four, B could see the second person's 16-second session with an 8%
estimate. A moved that session to the first person at five. The held reply
still passed the original request's nonce check and returned the old row.
A new request returned no rows. The grant never changed.

## Require a new projection

The opt-in [queued reader](../hum_local/sync_fresh_view.py) models two requests
per refresh. Use it with the synthetic [restricted viewer](scoped-dashboard.md)
and a channel that accepts a phone and encrypted request and returns an
encrypted reply. In the disposable fixture, after narrowing B's grant, the
controller can create the window like this.

```python
from hum_local.scoped_view import ScopedViewer
from hum_local.sync_fresh_view import queued_dashboard

viewer = ScopedViewer(root, lambda: queued_dashboard(service.query, "B", key))
```

The window clears the previous dashboard and details first. The reader uses
the queued response only to trigger a fresh request with a new nonce. Only the
second projection can reach the dashboard. A failure leaves the window empty
until an explicit refresh. The reader stores no snapshot, journal or household
revision. The ordinary local viewer and existing single-request service trial
are unchanged.

## Repeat the checks

Use Python 3.11+ with the [recovery-drill extra](../CONTRIBUTING.md#component-checks).
The window test also requires Tk and a display.

```powershell
python -B -s -X utf8 -Werror -m unittest tests/test_sync_fresh_view.py -v
```

December 27, 2026. All nine tests passed on Windows 11 ARM64 with CPython
3.12.10, Tk 8.6, SQLite 3.49.1 and cryptography 51.0.1, based on
[`b99d713`](https://github.com/qayshp/hum-local/commit/b99d7130b3df9b96e3749ad47c7172126376e3cc).
A separate reader process used a local pipe. A second check exercised the
actual Tk controls in a hidden window. Both used disposable synthetic inputs.

| Interruption or change | Result |
| --- | --- |
| A restarted with sharing off, then confirmed the pending move | A's [saved status](sync-status.md#recheck-status-after-restarting) retained the previous sync time, one pending change and a verified backup. After sync and another reopen, pending was zero and the backup stale. B saw zero sessions, people and brushes. The details button was disabled. |
| B was revoked with the same history, or the grant expired without a new decision | The fresh read failed. The window cleared on revocation and reopening the service did not restore access. |
| A successor took over with identical history and grants | The old writer could not answer the second request. Refreshing through the successor returned one measured session. |
| The channel replayed the first reply, disconnected or delayed the second reply by five seconds | The reader refused to return a dataset. A separate refresh after the simulated delay saw the reassignment. |

## Limits and next check

This protects the display from the queued **first** reply. An authorized
recipient can retain data already delivered. A change after the second
authorization can still race display. The five-second limit on the second
request is an experimental cutoff measured with a monotonic clock through
decoding. It cannot cancel blocked I/O, guarantee current access or clear a
snapshot already on screen. Refresh remains explicit.

The [loopback trial](sync-http.md#verification) later tested reassignment after a completed first HTTP reply. Next delay the second response and overlap two refreshes in the window. Require the latest authorized request to win, bound the whole wait and prevent a late result from repopulating a cleared window. The direct Windows checks above require no HTTP service, device or account.
