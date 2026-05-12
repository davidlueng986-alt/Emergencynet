# Civilian-App Integration Guide

How the **separate civilian self-help app** (sibling project, not in this
repo) talks to EmergencyNet base.

## Architectural separation

The civilian app and EmergencyNet are **two systems** with different
trust profiles:

| Concern | Civilian app | EmergencyNet (this) |
|---|---|---|
| Users | General public, untrained | Trained rescue operators |
| AI model | Gemma 4 E2B / E4B on phone | Gemma 4 E4B (field) + 26B-A4B (base) |
| Network | Internet-dependent for upload | LoRa mesh (operators) + Internet (civilian intake) |
| Identity | Anonymous (hashed phone_id) | Authenticated team_id in LoRa packets |
| Data validation | Phone-side schema only | Schema + 12-Q deterministic engine + 8 hidden risks |
| First-aid output | Rule-based + Gemma 4 free-text | START / JumpSTART deterministic + protocol citations |

This separation is **deliberate**. Mixing civilian distress reports
into the LoRa pipeline would (a) flood the band, (b) bypass operator
validation, (c) require LoRa hardware on civilian phones (unrealistic).
So civilian data only travels over the internet, ends up at base, and
gets surfaced on the dashboard map / civilian feed — but **never goes
back out over LoRa**.

## Civilian-app responsibilities

The civilian app (which is *not* this repo) must:

1. **Run Gemma 4 locally on the phone** for offline first-aid
   guidance — that part is always available.
2. **Provide a "Call Rescue" / "叫救援" button** that, when tapped,
   composes the distress payload and either:
   - POSTs to base immediately (if internet is up), OR
   - Stores in a local outbox queue (if internet is down).
3. **Periodically retry the outbox** in the background — once the
   phone detects connectivity, drain the queue oldest-first.
4. **Preserve the original incident timestamp** in the payload
   (`ts`) — base relies on this to render "submitted 47 min ago"
   correctly for delayed messages.
5. **Strip its own PII before POST.** Send a hashed `phone_id`, not
   a phone number. Keep the `raw_text` short.
6. **Honour the `duplicate: true` response** by clearing the outbox
   entry. The base will dedupe identical `incident_id` retries within
   6 h, so a successful "duplicate" response is the signal that the
   message already arrived.

## Wire format (POST body)

```json
{
  "incident_id":    "uuid-v4",
  "lat":            22.3193,
  "lon":            114.1694,
  "summary_en":     "person not breathing, suspect cardiac arrest",
  "raw_text":       "<original-language input the user typed/dictated>",
  "language":       "yue",
  "severity_hint":  "critical",
  "phone_id":       "anonymous-hashed-token",
  "ts":             1715420400.0,
  "queued_offline": false
}
```

Notes:
- `incident_id` — UUID generated on the phone at time-of-tap, **stable
  across outbox retries**. Required for dedup.
- `lat` / `lon` — phone GPS at time-of-tap. Required and validated.
- `summary_en` — concise English summary so base operators don't need
  to translate live. Phone-side Gemma 4 should produce this from
  `raw_text` before POST. ≤ 500 chars.
- `raw_text` — the original-language input from the user. Stored for
  later review / training. ≤ 1000 chars.
- `language` — ISO-ish code for the user's language. Falls back to
  `auto` if not provided.
- `severity_hint` — one of `critical | high | moderate | info`. The
  phone-side AI picks this; base treats it as advisory only.
- `phone_id` — hashed identifier so the same phone re-sending across
  network outages can be correlated without leaking PII.
- `ts` — when the user tapped "Call Rescue", **not** when the POST
  fired. Critical: an outbox-flushed message keeps the original `ts`.
- `queued_offline` — set to `true` if the message came from the outbox
  (i.e., the phone had no network at time-of-tap). Tells the base to
  apply the 6-hour dedup window instead of the default 60-second
  window.

## Base response (200 OK, or 400 on validation error)

Success:

```json
{
  "ok": true,
  "incident_id": "...",
  "duplicate": false,
  "error": null
}
```

Duplicate (outbox retry caught):

```json
{
  "ok": true,
  "incident_id": "...",
  "duplicate": true,
  "error": null
}
```

Either of these = the civilian app should mark the outbox entry as
delivered and stop retrying.

Validation failure:

```json
{
  "ok": false,
  "error": "lat/lon required and numeric"
}
```

Civilian app should fix the payload, not infinitely retry.

## Endpoint exposure (base side)

Two options. Either works.

### Option A — Gradio API (default; zero extra dependency)

The base dashboard's **Civilian intake** tab registers an API endpoint:

```
POST https://<your-base-host>:7861/gradio_api/call/civilian_distress
Content-Type: application/json

{
  "data": [{ <distress JSON above> }]
}
```

Gradio wraps the payload in `data: [...]`. Civilian app sends through
that envelope. Response carries `data: [{result JSON}]`.

### Option B — Dedicated Flask port

Apply this patch to `base_dashboard.py`:

```python
from flask import Flask
from threading import Thread
from .civilian_intake import make_flask_blueprint

flask_app = Flask("civilian_intake")
flask_app.register_blueprint(make_flask_blueprint(state.civilian_intake))

Thread(
    target=lambda: flask_app.run(host="0.0.0.0", port=7862),
    daemon=True,
).start()
```

Civilian app POSTs to:

```
POST https://<your-base-host>:7862/civilian/distress
Content-Type: application/json

{ <distress JSON above> }
```

(No Gradio envelope; raw JSON in/out.)

## Production hardening (out of POC scope)

| Concern | POC | Production |
|---|---|---|
| Auth | None | HMAC signature with rotating shared secret per civilian-app build |
| Cert pinning | None | Civilian app pins base's TLS cert fingerprint |
| Rate limit | None | Per-phone_id token bucket |
| Abuse triage | None | Spam / hoax detection before dashboard surfacing |
| PII | Phone-side hashing only | Server-side log redaction + retention policy |
| Privacy | None | Honor data-deletion requests per GDPR / local law |
| Encrypted-at-rest | None | All distress records DB-encrypted |

## Demo without a real civilian app

Use `curl` (see `docs/DEPLOYMENT_GUIDE.md` § Stage 7) or the **Manual
test injection** panel inside the base dashboard's Civilian intake tab.

Or run `scripts/demo_v5_e2e.py` for a programmatic three-message
demo (live + outbox + outbox-retry-dedup) that exercises the whole flow
with no HTTP.
