# Try the household service over loopback HTTP

Run two fictional clients and a temporary coordinator on **one computer**. Each client has a private journal in its own process. The coordinator runs in a third process on an OS-assigned IPv4 port at `127.0.0.1`. Its database survives service restarts during the exercise. The driver stops the listener and removes the temporary stores when it exits.

Use a clean checkout with Python 3.11+ and the [recovery-drill extra](../CONTRIBUTING.md#component-checks). There is no display, account, brush or real history requirement. The command accepts no arguments, addresses or file paths.

```sh
python -B -m hum_local.sync_http_trial
python -B -Werror -m unittest discover -s tests -p 'test_sync_http*.py'
```

## What to check

The [driver](../hum_local/sync_http_trial.py) starts four successive service processes. The trusted parent retains the temporary enrollment keys in memory between starts. Private control pipes carry invitations, scheduling and comparison evidence. The clients exchange history only through HTTP.

1. Enroll A and B with separate invitations. Stop the first process after 517 of A's 1,034 original bytes arrive. The active revision must stay at zero.
2. Reopen the same stores. Repeating the first chunk must leave the offset unchanged. Finish A, sync B, match the two brush aliases and check revision four. Stop the server. Both clients must still edit and export with one pending change each.
3. Commit B's correction at five. B deliberately discards the successful HTTP reply before local confirmation. Stop the server again.
4. After restart, A submits its concurrent correction and B retries. Require one dispute at six, then a review naming both decisions at seven. Compare the ordered log, projected history, portable ZIP and dashboard. Revoke B. Deny its dashboard and upload, retain its offline export with one new pending decision and leave A at seven.

A missing reply in this scenario is a client-side simulation. The [publication tests](sync-service.md#which-changes-survive) separately terminate a worker abruptly around the decision commit.

## Implemented HTTP subset

The [wire module](../hum_local/sync_http_wire.py) accepts a bounded subset of HTTP/1.1 with one request per connection. The [gateway and client](../hum_local/sync_http.py) use authenticated Fernet messages and canonical JSON inside them. The encrypted request binds protocol version, direction, synthetic household, phone, method, path and a fresh request ID. The reply must match. GET uses a bounded `X-Hum-Request` header. POST and PUT use `application/octet-stream`. No key is supplied in a URL. The transport does not follow redirects, use proxies or log requests. Failures return empty bodies.

| Route | Behavior |
| --- | --- |
| `POST /v1/enroll` | A trusted operator creates a short-lived invitation for one fictional device and profile scope. Redeeming it once yields a disposable key. Grant lifetime is ten minutes. |
| `POST /v1/uploads` | Reserve a synthetic original by size and SHA-256. Reuse an unexpired reservation for the same device key, collection and content so lost replies do not exhaust the quota. |
| `GET` or `PUT /v1/uploads/{id}` | Query the stored offset or append a bounded range. Only an exact repeat of existing bytes is harmless. Require the assigned synthetic fixture even for partial writes. |
| `POST /v1/changes` | Submit the confirmed cursor, prefix and ordered edits with digest references. Reassemble verified originals for the [service](sync-service.md) and recheck the uploads at publication. Return the bounded ordered history as metadata with a generation and digest. |
| `GET /v1/objects/{digest}` | Require a current full grant, a committed reference and the same generation for each 1,024-byte range. Check complete length, SHA-256 and ordered history digest before client acceptance. |
| `GET /v1/dashboard` | Request an opaque ticket, then redeem it once for the prepared dashboard. A restricted client can use only this route after enrollment. Recheck the same grant, writer and history before releasing rows. |

A dashboard ticket lasts ten seconds. A newer request replaces the prior ticket for that device. A stale ticket cannot consume a newer one. If the decision changes during the delay, discard the ticket and request a fresh view. The service cannot retract rows already delivered.

## Recovery and limits

- A lost enrollment reply requires a local operator to revoke the original grant before issuing `Gateway.invite(phone, profiles=scope, replace=True)`. Replacement may keep or narrow that scope. Unused invitations and dashboard tickets expire on gateway restart.
- Upload offsets survive a listener restart on the same store. Download prefixes live in the client transport's memory. A retry needs fresh authorized metadata and the same generation. A new client or changed generation starts that download over. The durable client cursor advances only after the complete exchange verifies.
- The test restricts capture files to the two synthetic exports. Original bytes travel separately over HTTP and are retained inline in the committed lab journal. Staged synthetic originals and SQLite stores are plaintext locally. Keep temporary folders private. Clean up only identified disposable trial directories if a forced interruption leaves files.
- The listener is local and serialized. Other local processes can reach its port. HTTP framing, paths, synthetic device labels, sizes and timing are visible. This trial has no TLS, platform keystore, durable invitation registry, general replay ledger or public deployment. Keep it isolated. A live pilot requires independent approval and further design.
- Full history replies retain the lab size limits. Paged changes, checkpoint expiry, arbitrary objects and an always-on host remain [design work](household-service.md#proposed-service-api). Separate Mac and Windows loopback runs do not send HTTP across the two machines.
