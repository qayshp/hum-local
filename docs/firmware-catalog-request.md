# Firmware catalog request recipe

**December 13, 2026.** This page gives the exact request for the live `gruware` catalog, so a token holder can make the call without guessing the signature. No token, serial or firmware image is recorded here. The route and its answers are in [the search record](firmware-recovery.md). A local read-only pass confirmed the token refresh route and the accepted field names; the token values are private.

## What the request needs

| Item | Value |
| --- | --- |
| Method and URL | `GET https://api.p.kolibree.com/v3/gruware/` |
| Client ID | `SWNta3JHcjJJcDZZS1pCeXB1TmMxYnA0ekxyNnNiR3hwbjNabm5JT0JFMA==` |
| Client secret | `8CIuV7M0UykkDApYAM1Sdxxd7k6YOet3Jn7ZZLbw8r3PXMVqai1-zt9gLtVUjdVRO78TWjzB13smW7s-SgSNAg` |
| Signature | `base64(HMAC-SHA256(secret, exact absolute URL))` |
| Account header | `x-access-token: <token>` |
| Other headers | `Accept: application/json`, `User-Agent: okhttp/4.12.0` |

The signature covers the full URL. It includes `https://`, the trailing slash and the query string in its exact order. One changed character, a redirect, or a reordered query gives HTTP 401 E03 "Wrong signature".

Do not put the token in a file in this repository, a commit or a shared log. Read it from the environment.

## Get a token first

The app pair cannot mint a catalog token. The catalog reads an account token from `x-access-token`. The public OAS at `/oas/api/v1/openapi.json` documents two account routes. Its base path is `/oas/api/v1`.

| Route | Body | Use |
| --- | --- | --- |
| `POST https://api.p.kolibree.com/oas/api/v1/auth/kolibree/tokens` | `{"grant_type":"refresh_token","refresh_token":"<token>"}` | Exchange an OAS refresh token; the app token is rejected here. |
| `POST https://api.p.kolibree.com/oas/api/v1/auth/kolibree/google` | `{"id_token":"<Google ID token>"}` | Sign in with Google. |

Observed on December 13:

- A dummy refresh token gives HTTP 400 `{"details":"Refresh token is invalid","message":"Invalid Refresh Token"}`.
- A password or client-credentials body gives HTTP 400 `'refresh_token' is a required property`. Those grants do not exist here.
- A dummy Google ID token gives HTTP 400 `{"details":"","message":"Invalid client"}`.
- `POST /oas/api/v1/auth/kolibree/revoke` gives HTTP 401 without a token.

The token used here came from a refresh token issued before the service retired. The app refresh route is live; a Google sign-in is untested. There is no self-service client-credentials or password route.

### The app refresh route (confirmed)

A Colgate Connect app token is not an OAS refresh token. The OAS `POST` route above rejects it. The app's route is a signed `GET` on the live host:

```text
GET https://api.p.kolibree.com/v3/accounts/refresh_token/?access_token=<old>&refresh_token=<refresh>
```

Send `x-client-id`, `x-client-sig`, `Accept: application/json` and `User-Agent: okhttp/4.12.0`. Sign the exact URL, including both query values and their order. Both values are required. The route returned HTTP 200 with a new `access_token`, `refresh_token`, `token_expires` and `id`. The old access token can be expired. `connect.api.colgate.com` does not resolve; the live host is `api.p.kolibree.com`.

Do not use the OAS `POST` route for this app token. The OAS route returned `Invalid Refresh Token` for it. Keep the token values out of Git.

The 2.17.0 APK embeds this Google client ID:

```
1056513413880-uucl1pck8s02p7refunesn4o48f5ot5i.apps.googleusercontent.com
```

It is a public app identifier, not a secret. A Google sign-in for this client needs the account owner and consent. I did not test it.

To exchange an OAS refresh token (not the app token):

```sh
curl -sS -X POST https://api.p.kolibree.com/oas/api/v1/auth/kolibree/tokens \
  -H 'Content-Type: application/json' \
  -d '{"grant_type":"refresh_token","refresh_token":"..."}'
```

Read `access_token` from the answer. Keep the refresh token and the access token out of Git.

## Check the signing code first

This pair is from the Unity catalog and is known to return HTTP 200:

| Item | Value |
| --- | --- |
| URL | `https://api.p.kolibree.com/v1/assetbundle/?os_device=IOS&loader_version=3.0.3` |
| Expected `x-client-sig` | `zZdKVcmJHe4UZniuSz9IbdsrcKNC/DvQar80bEKU0VU=` |

If your code gives a different value, stop. The server will answer 401 E03. The cause is usually a missing query string, a changed parameter order, or a newline in the secret.

## Send the request

The tool reads the token from `KOLIBREE_ACCESS_TOKEN`. It prints the status and body and never prints the token.

```sh
KOLIBREE_ACCESS_TOKEN=... python -B tools/request_gruware.py
```

With the serial and every candidate shape:

```sh
KOLIBREE_ACCESS_TOKEN=... python -B tools/request_gruware.py --serial <serial> --fw 0.0.0 --candidates --save private/firmware-probes
```

`--save` writes each URL, status, headers and body to a JSON file. Keep that directory out of Git, because the body can identify the brush. `--self-test` checks the signing code with the vector above. `--fw` defaults to the known installed `2.0.18`; pass `0.0.0` to ask for the current package.

Minimal code, if the tool cannot be used:

```python
import base64, hashlib, hmac, urllib.request

client_id = "SWNta3JHcjJJcDZZS1pCeXB1TmMxYnA0ekxyNnNiR3hwbjNabm5JT0JFMA=="
secret = "8CIuV7M0UykkDApYAM1Sdxxd7k6YOet3Jn7ZZLbw8r3PXMVqai1-zt9gLtVUjdVRO78TWjzB13smW7s-SgSNAg"
token = "<account token>"
url = "https://api.p.kolibree.com/v3/gruware/?model=he1&hw=3.2"
sig = base64.b64encode(
    hmac.new(secret.encode(), url.encode(), hashlib.sha256).digest()
).decode()
request = urllib.request.Request(
    url,
    headers={"x-client-id": client_id, "x-client-sig": sig, "x-access-token": token},
)
print(urllib.request.urlopen(request).read().decode())
```

## Parameters

| Variant | Query | State |
| --- | --- | --- |
| Two inputs | `?model=he1&hw=3.2` | Accepted: HTTP 204 with no offer. The names passed validation; the answer does not show that the server read both values for a brush. The server names `hw`, not `hardware`. |
| Four inputs | `?model=he1&hw=3.2&serial=<serial>&fw=2.0.18` | Confirmed. `fw` is the installed version. `fw_version`, `firmware` and `firmwareVersion` return 400 "Not allowed." |

The no-query answer names `model` and `hw`. A request with `hardware` returns 400 `{"hw": ["This field is required."]}`. The four-input route adds `serial` and `fw`. The installed `2.0.18` returned 204. A caller-supplied `fw=0.0.0` returned 200 with the current package. A two-input 204 is not evidence of a manual lookup; it may mean no match or no eligible update. Record clearly that the lower value was supplied by the caller, not read from the brush.

`--candidates` tries these in order: no query, the two-input form, the four-input form with the serial, then the v2 route. The no-query call is first because its error names the required inputs.

Do not try a POST to the catalog. `OPTIONS /v3/gruware/` returns 200 with `Allow: GET`; the server accepts only GET. The app data class fields are `toothbrushModel`, `hardwareVersion`, `serialNumber` and `firmwareVersion`, but they belong in the query, not a POST body.

## The serial

A serial was reported on December 13 from outside this repository. It is not recorded here. Pass it at call time, exactly as printed. The successful call used the lowercase form; uppercase is an untested fallback. Do not commit it.

The installed firmware value is `2.0.18`, the version on the three tested HE1 handles. It is a query input, not a reading from the brush. The catalog answered 204 for `2.0.18`, which means no update was offered. A caller-supplied `0.0.0` returned 200 with the current 2.0.18 package. Record clearly that the lower value was supplied by the caller.

## Read the answer

| Answer | Meaning | Next step |
| --- | --- | --- |
| 200 with a body | The catalog answered. | Save the full body at once. Record every link, filename, version and checksum. |
| 204 | No update offered for these inputs. | Record it. Do not call it proof that the service is empty. |
| 400 or 422 | Parameter problem. | Use the field name in the body. |
| 401 E03 | Signature mismatch. | Re-sign the exact URL. Check the trailing slash and the query order. |
| 401 E05 | Invalid token. | The token is not an account token. Get a fresh one. |
| 401 E06 | Access token expired. | Refresh with the app `GET /v3/accounts/refresh_token/` route. |
| 404 E531 | No token read. | The header name is wrong or the value is empty. |
| 403 | Edge block. | Record the body. Do not retry fast. |

## Save and record

- Put the exact URL, UTC time, status, response headers and body in [the probe evidence](../evidence/firmware-catalog-probes.json) or a new evidence file.
- Record the file link, filename, version and checksums immediately. A link can expire.
- Keep the firmware file outside Git. Record its byte size and SHA-256.
- Do not flash, connect a brush or start an update. This recipe is a read-only request.

## Limits

- A token was recovered from a preserved December 11 snapshot. The token values are not recorded. The authenticated answer was observed on December 13; the recipe still depends on a token source.
- `model` and `hw` passed validation, and `fw` changed the answer: 204 for 2.0.18 and 200 for 0.0.0. `serial` was accepted, but its effect was not isolated. The v2 route was not tested with these fields.
- The app refresh route was tested with the recovered token. The OAS refresh route rejected that token. A real Google ID token is still untested.
- The token may be tied to an account that no longer exists. The refresh route accepted the old pair once and rotated the refresh token.
- The ZIP entries are named `encrypted.bin` and `encrypted.dat`. A [static package analysis](firmware-package-analysis.md) decoded the descriptor but not the image. No flashing was attempted.
- The catalog accepts only GET. A POST is not a valid fallback.
