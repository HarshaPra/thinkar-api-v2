---
name: thinkar-api-v2
description: Build a client app (iOS, Android, React Native/Expo, web or API client) on ThinkAR API V2. Two tasks. (1) Migrate from API V1 (/api/v1, JWT + refresh token, terminals, separate translation host) to V2 (/v2, session token, devices, one host). (2) Add V2 plans and subscriptions for AiLENS or a partner glasses app, covering x-app-key sign-in, x-device-id, /v2/me/plans, /v2/me/subscription, App Store and Google Play purchases (StoreKit 2, Play Billing, expo-iap), restore, usage, and the server's refusals (SUBSCRIPTION_*, STORE_*, subscription_refused, service_refused, close 4402). Use when code calls /api/v1/..., auth/refresh, terminals/*, the /live-agent Socket.IO namespace or ws/translate_v2; when the user asks to migrate, port or upgrade to API V2; or when the user asks to add, sell, show, restore or test subscriptions, plans, in-app purchases, quotas or usage limits, or asks about the store set-up (Apple .p8 key, Google service account, product IDs).
---

# ThinkAR API V2

You are changing a **client application** that talks to ThinkAR API V2. The facts below were checked against the API source. **Do not guess beyond them.**

## 0. Pick the task
| What you see or are asked | Task | Follow |
|---|---|---|
| Code calls `/api/v1`, `auth/refresh`, `terminals/*`, `translate_v2`, a separate translation host or the legacy MBNetwork hosts; or "migrate / port / upgrade to V2" | **A. Migrate V1 → V2** | §1, then Part A |
| The app is already on V2, and the user wants plans, subscriptions, in-app purchases, restore, usage or quota handling | **B. Add V2 subscriptions** | §1, then Part B |
| Both | **A, then B** | Finish and verify Part A first. Subscriptions need V2 sessions, string device ids and the V2 error parser |
| The codebase is the internal OTA firmware tool | **A, OTA case** | §1, Part A and `references/migration/ota-tool-v2.md` |

If you can't tell, ask the user which task they want.

## Reference documents (read the ones for your task before changing code)
| File | Task | Use it for |
|---|---|---|
| `references/v2-technical-inventory.md` | A and B | V2 behavior only: auth, every endpoint, models, headers, errors, WebSocket protocols. §C.10 summarizes subscriptions |
| `references/migration/api-v1-to-v2-migration-guide.md` | A | **Primary source for migration.** Endpoint mapping, before/after examples, errors, client steps, checklist, troubleshooting |
| `references/migration/v1-to-v2-migration-analysis.md` | A | Field-by-field diffs, breaking changes, the "Needs manual review" list |
| `references/migration/v1-api-endpoints.md` | A | V1 behavior only: what the old code was calling |
| `references/migration/ota-tool-v2.md` | A (OTA tool only) | The internal OTA firmware tool (Android and iOS). Read it only when the codebase is the OTA tool |
| `references/subscriptions/v2-subscription-integration-guide.md` | B | **Primary source for subscriptions.** Concepts, the purchase flow, restore, usage, refusals, checklist, troubleshooting |
| `references/subscriptions/v2-subscription-admin-guide.md` | B (set-up only) | The human set-up in App Store Connect, Play Console, Google Cloud and the ThinkAR portal: products, the Apple .p8 key, the Google service account, notifications, registering the app and its plans. Use it to tell the user what set-up is still needed, and to answer where a value comes from (bundle ID, Apple ID, Issuer ID, Key ID, package name, product and base plan IDs). Never do these steps in code |

If two documents disagree, the task's **primary source** wins (the migration guide for A, the subscription guide for B). Then report the conflict to the user.

---

## 1. Core rules (every task)

1. **Never invent a mapping, field, event or code.** If something isn't in the references, don't make it up. Mark it with the task's marker, `TODO(v2-migration): needs manual review — <reason>` (Part A) or `TODO(v2-subscriptions): needs manual review — <reason>` (Part B), and list it in your final report.
2. **Keep the current behavior unless the V2 contract forces a change.** Don't refactor unrelated code.
3. **Ask before destructive or ambiguous changes**, for example deleting a feature or screen.
4. **Never put secrets in code or logs:** session tokens, one-time tickets, push tokens, store account tokens, purchase tokens and signed transactions.
5. **Authenticate with the V2 session token.** Mobile and API clients send `Authorization: Bearer <session token>`; only browsers use the cookie. Never move a native app to cookies. There is no refresh token.
6. **Ids are strings.** User, device, plan, subscription and firmware-release ids are UUID strings. The glasses' numeric user id is `user.glassUserId`.
7. **camelCase in V2 REST bodies.** WebSocket and Socket.IO query params stay snake_case.
8. **Parse errors only from `error.code`.** Never branch on `message`. The envelope is `{ "error": { "code", "status", "message", "details?" } }`.
9. **The server decides what the user may use.** Never gate a feature on the phone from cached plan data, a timer or a store receipt. Call the feature and handle the refusal.
10. **Keep each base URL in one place**, and each header builder in one place.
11. **Every app sends its app key at sign-in.** `x-app-key: <app key>` on every call that creates a session (email, social and email-code sign-in, and sign-up verification), in **every** app:
    - AiLENS: `ailens`.
    - Any other app (a partner app, or an internal tool such as the OTA tool): its own key. A ThinkAR super-admin registers the app in the portal (**Subscriptions → Apps → Register app**, in every environment) and gives the **Key** to the user. **Ask the user for it; never invent one.** Until you have it, leave the task's TODO marker (core rule 1), e.g. `TODO(v2-migration): needs value — app key`, and keep the app building.
    - Keep the key in the app's configuration, in one place. A key not registered in an environment refuses every sign-in there (`400 APP_KEY_INVALID`).
    - Today a sign-in with no key still counts as AiLENS, but that fallback is being removed: never leave the key out.
    - Only AiLENS sends `x-install-id`. Every other app must not.

---

# Part A. Migrate V1 → V2

## A1. Migration rules
These add to the core rules (§1).

1. **Don't implement the open items** (§A7.1). Leave a `TODO(v2-migration): needs manual review — <item>` and report it. The items in §A7.2 are resolved: apply those answers.
2. **Migrate auth first.** Every other V2 call depends on the session token.
3. **One credential model per client.** Don't let V1 tokens and V2 tokens coexist in the same request path. Delete V1 token storage once V2 auth works.
4. **Don't add a refresh flow.** V2 has no refresh token and no refresh endpoint. Remove all V1 refresh code and expiry timers.
5. **Never use the JWT from `GET /v2/auth/token`** as a credential. `/v2` endpoints only accept the session token.
6. **Don't port the V1 `subscription` object.** It is deprecated and has no V2 mapping (§A7.2). Selling or showing plans on V2 is Part B, and only if the user asks for it.
7. **Add the app key** (core rule 11). V1 apps never sent one, so every migration adds it, AiLENS included.
8. **The OTA tool is a separate case.** If the codebase matches "How to recognise it" in `references/migration/ota-tool-v2.md`, follow that file where it differs from this one.

---

## A2. Migration workflow

### Step 1: Find every V1 touchpoint
Search the codebase for these patterns, and list every hit with its file and line:

```
/api/v1            auth/signin       auth/signup        auth/refresh       refreshToken
refresh_token      expiresAt         auth/signout       send-otp           verify-otp
resend-verification  reset-password  update-password    change-email       delete-account
signin-oauth       /user             app-version        firmware/latest    firmware/download
update-log         terminals         me/terminals       Idempotency-Key    cloud_token
cloud_token_ble    claim             mac_ble            device_token       firmware_ver
/live-agent        analyze_image     video_stream       stop_agent         macId
translate_v2       auth_token        source_text        thinkar-dev-ai-agent
release_directive  reserved_by_other RESERVED_BY_OTHER  UNSUPPORTED_MODEL  device_type
request_configuration_sn  claim_after_reset_allowed  imagelnfo  take_photo  take_AI_photo
bg_image           birthday          height             weight             gender
4.216.186.250      10.1.12.32        /api/v4            /api/v2/firmware   userSetup
captcha            chat/completions  google/translate   upload/logs        0xE0000000
subscription       x-app-key          x-install-id
```
Also find: the base-URL constants, the auth header builder, token storage, the error parser, and every model with integer `id` fields for users, devices or firmware.

### Step 2: Map each touchpoint
- Use the endpoint matrix in §A4 below, then confirm the details in `references/migration/api-v1-to-v2-migration-guide.md` §5–§7.
- Classify each one: Renamed, Changed, Replaced, Removed, New, or **Needs manual review**.

### Step 3: Migrate, in this order
1. Configuration: base URLs (§A3.1).
2. Authentication: sign-in (with `x-app-key`), token storage, headers, sign-out, 401 handling (§A3).
3. The error parser (§A5).
4. User / profile.
5. Devices.
6. Firmware.
7. App update check.
8. Live agent (Socket.IO).
9. Live translation (WebSocket).
10. Legacy MBNetwork clients (§A4.5).
11. Optional V2 features (push token, device removals): only if the user asks.
12. Subscriptions: only if the user asks. That is Part B, after this migration is verified.

### Step 4: Verify
- Update or add tests for every changed call.
- Run the project's build, lint and tests. Fix anything you broke.
- Walk through the checklist in `references/migration/api-v1-to-v2-migration-guide.md` §10.

### Step 5: Report
End with the report format in §A8.

---

## A3. Authentication (the most important part)

### A3.1 Base URLs
| What | V1 | V2 |
|---|---|---|
| REST | `https://<host>/api/v1` | `https://<host>/v2` |
| Socket.IO (live agent) | `https://<host>` + `/live-agent` | `https://<host>` + `/live-agent` (path `/socket.io/`, not under `/v2`) |
| Live translation | `wss://<translation-host>/ws/translate_v2` (separate host) | `wss://<host>/v2/translation/live` (API host) |

Keep each base URL in **one** place. Remove the separate translation host.

### A3.2 Sign-in
| Flow | V2 call | Body |
|---|---|---|
| Email + password | `POST /v2/auth/sign-in/email` | `{ email, password, rememberMe? }` |
| Google / Apple | `POST /v2/auth/sign-in/social` | `{ provider, idToken: { token, nonce? } }`. **`idToken` is an object now** |
| Email code | `POST /v2/auth/email-otp/send-verification-otp` `{ email, type: "sign-in" }`, then `POST /v2/auth/sign-in/email-otp` `{ email, otp }` | Creates the account if none exists |
| Sign-up | `POST /v2/auth/sign-up/email` `{ email, password, name }` → `{ token: null, user }` | `token: null` is **expected**; it is not an error |
| Verify sign-up code | `POST /v2/auth/email-otp/verify-email` `{ email, otp }` → `{ status, token, user }` | Signs the user in |

Rules for all sign-in calls:
- **Token:** read the session token from the `set-auth-token` **response header** or the body `token`. They're **different strings** (signed vs plain); both are valid as Bearer. **Store exactly one** in secure storage and use only that one.
- **`x-app-key` (every app):** send the app's key on **every** call that creates a session (core rule 11). AiLENS: `ailens`; other apps: the key from the portal. `400 APP_KEY_INVALID` is a set-up error (the app isn't registered in that environment), not a wrong password.
- **`x-install-id` (AiLENS only):** send it on **every** call that creates a session. It's a UUID generated once per install and persisted. This turns on "one phone per account": a newer phone signing in signs the older phones out. Every other app (partner apps, the OTA tool) must not send it.
- **Passwords:** 12–128 characters. Update client-side validation.
- **Sign-in response fields:** the V1 fields `accessToken`, `refreshToken`, `expiresIn`, `expiresAt`, `profile`, `user_role` and `subscription` no longer exist. Read the user from `GET /v2/me` or `GET /v2/auth/get-session`. Don't port `subscription`: it is deprecated (§A7.2).

### A3.3 Authenticated requests
| Client | How |
|---|---|
| Mobile / API | `Authorization: Bearer <session token>` |
| Browser | No header. Send `credentials: "include"`; the `HttpOnly` cookie carries the session. The origin must be on the V2 allowlist |

### A3.4 Sign-out (order matters)
1. `DELETE /v2/me/push-token` `{ token }`: **first**, if push is registered. After sign-out it returns `401` and the phone keeps receiving pushes.
2. `POST /v2/auth/sign-out` → `{ success: true }`. The session is deleted on the server.
3. Clear local state.

### A3.5 Session expiry and 401 handling
- Sessions last 7 days and renew automatically with use. There is **no refresh**.
- The server can end a session at any time: sign-out, a password reset (ends **all** sessions), account deletion, or a newer phone signing in.

| Response | Handling |
|---|---|
| `401` (`UNAUTHENTICATED`, `ACCOUNT_DELETED_BY_ADMIN`) | Clear the session and go to sign-in |
| `403 AUTH_MUST_CHANGE_PASSWORD` | Go to change password |
| `403 AUTH_REAUTH_REQUIRED` | Ask the user to re-authenticate, then retry |
| `400 AUTH_INVALID_OTP` | Wrong or expired code. **Not a sign-out.** (V1 returned 401 here.) |

### A3.6 Password and email
| V1 | V2 |
|---|---|
| Reset: `reset-password` → `verify-otp(recovery)` → `update-password` + Bearer | `POST /v2/auth/email-otp/request-password-reset` `{ email }`, then `POST /v2/auth/email-otp/reset-password` `{ email, otp, password }` (no Bearer). Or the link flow: `/v2/auth/request-password-reset` + `/v2/auth/reset-password` `{ newPassword, token }` |
| Signed-in password change `{ password }` | `POST /v2/auth/change-password` `{ currentPassword, newPassword, revokeOtherSessions? }` |
| Signed-in "verify an email code, then set a new password" | **No V2 equivalent.** Use the reset flow above. It works signed in, and it signs out **every** session, so go to sign-in afterwards |
| Change email: request + verify code | `POST /v2/auth/change-email` `{ newEmail, callbackURL }` → `{ status: true }`. **Remove the code-entry screen.** It returns success even if the email is already taken. See below |
| `POST /auth/delete-account` | `DELETE /v2/account` `{ password }`. Social-only accounts must have signed in less than 5 minutes ago. Errors: `403 AUTH_REAUTH_REQUIRED`, `409 ACCOUNT_SOLE_OWNER` |

- **Reset for a passwordless account** (Google / Apple only) returns success but sends no email. When signed in, hide "change password" if `user.canChangePassword` is `false`.
- **Change email, verified account: two links.**
  1. Link #1 goes to the **current** address.
  2. Clicking it sends link #2 to the **new** address.
  3. Clicking #2 changes the email.
  - An unverified account changes at once.
  - The links open in the browser. Pass `callbackURL` with the app's deep-link scheme (`ailens://`, `ailensqa://`, `ailensstaging://`) so each click returns to the app. A failure redirects with `?error=TOKEN_EXPIRED` or `INVALID_TOKEN`.
  - The app session is **kept**. There's no push: read the new email from `get-session` on foreground or on the deep link. Tell the user to check both inboxes.
- **Email-code types:** `email-verification`, `sign-in`, `forget-password`. Delete the V1 types `invite` and `email_change`. Sending `type: "change-email"` returns `400`.

### A3.7 Profile
| V1 field | V2 |
|---|---|
| `name` | `name`, changed with `POST /v2/auth/update-user { name }` |
| `img` | `image` (in `get-session`), changed with `POST /v2/auth/update-user { image }` (a URL). A photo file can be uploaded with `PUT /v2/me/avatar` (JPEG, PNG or WebP, up to 2 MB → `{ avatarUrl }`, a short-lived link: don't store it). The upload doesn't change `image` |
| `phone`, `birthday`, `gender`, `height`, `weight`, `bg_image`, `language` | **Not in V2.** Remove them from models and UI, and remove the V1 profile update call (ask first, core rule 3) |

---

## A4. Endpoint matrix (quick reference)

| V1 | V2 | Notes |
|---|---|---|
| `POST /api/v1/auth/signup` | `POST /v2/auth/sign-up/email` | `displayName`→`name`; `phone` removed |
| `POST /api/v1/auth/signin` | `POST /v2/auth/sign-in/email` | |
| `POST /api/v1/auth/signin-oauth` | `POST /v2/auth/sign-in/social` | `idToken` → `{ token, nonce }` |
| `POST /api/v1/auth/refresh` | — | **Remove** |
| `POST /api/v1/auth/signout` | `POST /v2/auth/sign-out` | Push token first (§A3.4) |
| `POST /api/v1/auth/send-otp` | `POST /v2/auth/email-otp/send-verification-otp` | Add `type` |
| `POST /api/v1/auth/verify-otp` (signup) | `POST /v2/auth/email-otp/verify-email` | `token`→`otp`; no `type` |
| `POST /api/v1/auth/verify-otp` (magiclink / email) | `POST /v2/auth/sign-in/email-otp` | `token`→`otp` |
| `POST /api/v1/auth/verify-otp` (recovery) | `POST /v2/auth/email-otp/reset-password` | Code + new password together |
| `POST /api/v1/auth/resend-verification` | `POST /v2/auth/email-otp/send-verification-otp` | `type: "email-verification"` |
| `POST /api/v1/auth/reset-password` | `POST /v2/auth/email-otp/request-password-reset` | Or the link flow |
| `POST /api/v1/auth/update-password` | `POST /v2/auth/change-password` (signed in) / reset endpoints (recovery) | |
| `POST /api/v1/auth/change-email/request` | `POST /v2/auth/change-email` | Link-based |
| `POST /api/v1/auth/change-email/verify` | — | Remove |
| `POST /api/v1/auth/delete-account` | `DELETE /v2/account` | |
| `GET /api/v1/user` (array) | `GET /v2/me` `{id, email, name}` / `GET /v2/auth/get-session` | Object, UUID `id`; `glassUserId` and `image` in get-session (§A3.7) |
| `GET /api/v1/app-version/check?platform&version` | `GET /v2/app-releases/check?platform&build&osVersion` | Response `{ status: up-to-date \| optional \| forced, release, storeUrl }`; never 404 |
| `GET /api/v1/firmware/latest/{deviceType}` | `GET /v2/devices/{id}/firmware/check?currentVersion=` | By owned device UUID; the server picks the firmware (§A4.4) |
| `GET /api/v1/firmware/download/{id}` | — | Use `release.url` (valid 15 min) |
| `POST` + `PATCH /api/v1/firmware/update-log` | `POST /v2/devices/{id}/firmware/updates` | **One** report at the end: `{ releaseId, status, error?, sdkVersion, startedAt, endedAt }` |
| `POST /api/v1/terminals/verify` | `POST /v2/devices/lookup` `{ macAddress }` | No `cloud_token`: the app generates it (§A4.3) |
| `POST /api/v1/terminals/bind` | `POST /v2/devices/bind` | camelCase; **no** `Idempotency-Key`, `cloud_token`, `claim`, `device_type` or `request_configuration_sn`. Send `modelCode` |
| `POST /api/v1/terminals/{id}/unbind` | `POST /v2/devices/{id}/unbind` `{ cause? }` | → `{ released }` |
| `POST /api/v1/terminals/{id}/name` | `POST /v2/devices/{id}/rename` | |
| `GET /api/v1/me/terminals` | `GET /v2/devices?limit&cursor` | `{ devices, nextCursor }` |
| Socket.IO `/live-agent` | Socket.IO `/live-agent` | §A6.1 |
| `wss://…/ws/translate_v2` | `wss://<host>/v2/translation/live` | §A6.2 |

### A4.1 Device field renames
| V1 | V2 |
|---|---|
| `mac_ble` | `macAddress` |
| `mac_bt` | `macAddressBt` |
| `model` | `modelCode`: **last 4 hex digits only** (`0215000A` → `000A`) |
| `device_token` | `deviceToken` |
| `firmware_ver` | `firmwareVersion` |
| `serial` | `serialNumber` |
| `frame_version` | `frameVersion` |
| `bound_at` | `boundAt` |
| `terminal` / `terminals` | (unwrapped device) / `devices` |

- **Device `status`** now means the hardware state (`provisioned | retired | blocked`), **not** the binding. Ownership = the device appears in `GET /v2/devices`.
- **`modelCode` format:** exactly 4 uppercase hex digits, e.g. `0000`, `000A`, `0007`. The server trims and upper-cases it, then needs an **exact** match: a `02 15` prefix (V1's `0215000A`), a `0x` prefix or missing leading zeros link to no model, and the firmware check returns `unknown-model`. Known codes: `0000` Bach, `0002` Picasso, `0003` Mozart, `0004` Handel, `0005` G12X1, `0007` G07S5 (Ultra), `0008` G12S0, `0009` G07S3, `000A` G09, `0100` Ring.
- **Lookup states:** `available`→`claimable`, `owned_by_you`→`owned_by_me`, `owned_by_other` (unchanged), plus the new states `unregistered`, `blocked`, `retired`.

### A4.2 Other field renames
| V1 | V2 |
|---|---|
| `startTime` | `startedAt` |
| `endTime` | `endedAt` |
| `failureReason` | `error` |
| `releasenotes` | `notes` |
| `is_mandatory` / `isMandatory` | `mandatory` |
| `download_url` | `release.url` |
| `forceUpdate` / `hasUpdate` | `status` |
| `accessToken` / `access_token` | `token` |
| `img` | `image` |
| `device_type` (bind) | `modelCode` |

### A4.3 Glasses pairing and binding
Full details: `references/migration/api-v1-to-v2-migration-guide.md` §6.8.

**First-time bind:**
1. `POST /v2/devices/lookup { macAddress }`. Continue **only** on `claimable` or `owned_by_me`.
2. Generate the cloud token in the app, fresh on every pairing connect: `(unixSeconds & 0xFFFFFF) | 0xE0000000` (`0xE1000000` for rings). The server no longer issues one.
3. Connect over BLE with that cloud token and `userId` = `user.glassUserId` (integer, from `get-session`). **Never** use the UUID. Use the same number on every connect.
4. The handshake returns `deviceToken` (decimal string).
5. `POST /v2/devices/bind { macAddress, deviceToken, modelCode, serialNumber, firmwareVersion, … }` (`modelCode` as 4 hex digits, §A4.1). Store the returned `deviceToken` in secure storage, keyed by MAC.

**Other cases:**

| Case | What to do |
|---|---|
| Reconnect (reinstall, new phone) | Use the stored `deviceToken` from `GET /v2/devices`. Never fall back to a fresh pairing |
| Glasses reject the stored token (iOS `ERROR_SE_VALUE`, code 8) | Clear the stored token; send the user to add the device |
| Glasses reject a fresh pairing (old binding on the glasses; V1 `release_directive`) | Once per session: connect with the bare key `0xE0000000` → BLE unbind command → wait 500 ms → pair again. Only after `lookup` said `claimable` / `owned_by_me` |
| V1 `reserved_by_other` / `RESERVED_BY_OTHER` | Gone; V2 has no reservation. Remove the "try again in N seconds" UI |
| Factory-reset takeover (V1 `claim: true`) | No customer path. Remove the claim UI (ask first, core rule 3). Show "These glasses are still linked to another account. Ask the previous owner to remove them in the app, or contact support." |
| The owner wipes their own glasses | `POST /v2/devices/{id}/unbind { "cause": "factory_reset" }` |
| Model not supported (V1 `UNSUPPORTED_MODEL`) | Gone. A bind never fails because of the model |

### A4.4 Firmware model
- V2 picks the firmware from the device's **server-side model**. The client can't change it.
- A bind sets the model only if the device has none yet. Staff manage models after that.
- Remove client-side model overrides. For example, V1 iOS requested Bach firmware for G09NBA glasses, which report the G09 code `000A`. Before removing an override, flag it in the report: someone who manages device models must confirm which model the code points to in production (§A7.1).
- `status: "unknown-model"` means the device has no model.
- Firmware check and report only work **after bind**: any device the user doesn't own returns `404 DEVICE_NOT_FOUND`. There is no check by MAC address.

### A4.5 Legacy MBNetwork services
Clients for the older backend at `4.216.186.250` (ports `8066`, `8069`, `8074`) and `10.1.12.32` are **retired**. Move each call to V2:

| Legacy | V2 |
|---|---|
| `/api/v1/users/*`, `/api/v1/captcha/*`, `/api/v1/userSetup/*` | `/v2/auth/*`, `/v2/me`. No captcha |
| `/api/v4/terminals/*` | `/v2/devices/*` |
| `/api/v2/firmware/*` | `/v2/devices/{id}/firmware/check`, `/firmware/updates` |
| `/api/v1/chat/completions` | Live agent `message` event (§A6.1) |
| `/api/v1/google/translate` | Live translation (§A6.2) |
| `/api/v1/upload/logs` | `POST /v2/reports` (attachments up to 25 MB) |

Whether those servers still answer is an operations question. Don't decide it in code.

---

## A5. Errors

- **V2 format, always:** `{ "error": { "code", "status", "message", "details?" } }`. Replace every V1 error parser with one that reads `error.code`.
- **`details`** (`[{ field, code }]`) appears on `/v2` resource endpoints only. `/v2/auth/*` validation errors have **no** `details` (for example a too-short password → `400 VALIDATION_FAILED`).
- **Device codes:**

  | V1 | V2 |
  |---|---|
  | `OWNED_BY_OTHER` | `409 DEVICE_ALREADY_OWNED` |
  | `DEVICE_UNAVAILABLE` | `409 DEVICE_BLOCKED`, or `404 DEVICE_NOT_PROVISIONED` (retired) |
  | `DEVICE_NOT_PROVISIONED` | unchanged (404) |
  | `DEVICE_TOKEN_INVALID` | unchanged (422) |
  | — | `409 DEVICE_CONTENDED`: retry the same bind **right away**; there is no retry delay |
  | `FORBIDDEN` (not your device) | `403 DEVICE_NOT_OWNED` |

- **Removed codes:** `CLOUD_TOKEN_EXPIRED` (410), `INVALID_CLOUD_TOKEN`, `MISSING_IDEMPOTENCY_KEY`, `IDEMPOTENCY_MISMATCH`, `CLAIM_RATE_LIMITED`, `INVALID_CLAIM_TOKEN`, `RESERVED_BY_OTHER`, `UNSUPPORTED_MODEL`. Delete the handlers for them.
- **`DEVICE_CONTENDED` is not `RESERVED_BY_OTHER`.** It means the bind raced with a simultaneous unbind. Don't carry over V1's `retry_after_seconds` wait.
- **Unknown device id:** unbind returns `200 { released: false }` (V1: 404); rename returns `403 DEVICE_NOT_OWNED` (V1: 404).
- **Rate limits:** `429 RATE_LIMITED`. Honor the `retry-after` header.
- **Plan and store codes** (`SUBSCRIPTION_*`, `STORE_*`, `APP_KEY_INVALID`) belong to Part B: §B3.5.
- Full tables: `references/migration/api-v1-to-v2-migration-guide.md` §8.

---

## A6. Real-time

### A6.1 Live agent (Socket.IO `/live-agent`)
- **Auth:** handshake header `authorization: Bearer <V2 session token>`. Only the header is accepted.
- **Query params:**
  - Rename `language`→`app_language` and `macId`→`device_mac`.
  - Keep `device_type`, `firmware_version`, `timezone`, `city`, `country`, `current_date`, `current_time`.
  - Add `platform` and `resume_key`.
  - Drop `sessionType`.
- **Client → server:**
  - Keep `audio_stream` (base64 PCM16 16 kHz) and `message` (string or `{ text, city?, country? }`).
  - Hang up with `close_session`.
  - **Remove** `analyze_image`, `video_stream`, `stop_agent`, `client_ready_to_speak` and `user_interrupt`.
- **Tool calls:** ack every `device_tool_call` **right away**. The ack is passed to the model as the tool result. The server's tool timeout is **10 s** by default; 30 s is only the socket's backstop.
- **Photos.** The two photo tools need **different** replies:

  | Tool | Ack | Then |
  |---|---|---|
  | `thinkar_device_tool_page_take_AI_photo` | `{ acknowledged: true }`, at once. Don't wait for the image | Emit `photo_tool_response` `{ status: "ok", data: { image: <base64 JPEG, no data: prefix> } }`. On a failed capture, emit `{ status: "error", data: { message } }` |
  | `thinkar_device_tool_page_take_photo` (save on the device, no AI) | `{ status: "ok", data: { message } }` | **Nothing.** Never emit `photo_tool_response`: the server sends every such image to the model |

  - **Size:** the whole message must be under **1 MB**. Keep the JPEG under about 700 KB. An oversized message drops the socket and ends the call.
  - `imageInfo` is optional and ignored.
  - QR scans use `qr_scan_tool_response` with the same shape.
- **Server → client:**
  - Unchanged: `gemini_session_opened` (save `resume_key`), `gemini_audio`, `gemini_output_transcript`, `gemini_input_transcript`, `gemini_turn_complete`, `gemini_interrupted`.
  - `error` replaces `gemini_error`.
  - New: `session_revoked`, which means sign in again.
  - New with plans: `subscription_refused` (the plan refused or ended the call; don't reconnect) and `service_refused` (one use refused; the call goes on). See §B3.4.
  - Remove the handlers for events V2 no longer sends (`gemini_response`, `gemini_request_lost`, `dual_session_error`, `connection_error`, …).

### A6.2 Live translation (`wss://<host>/v2/translation/live`)
- **Auth:** an `Authorization` header on the upgrade, the cookie, or `?ticket=<one-time ticket>` from `GET /v2/auth/one-time-token/generate` (single use, 1 minute). **Remove `auth_token`.** `?token=` is rejected in production.
- **Query:** `source_lang` (default `auto`), `target_lang` (default `en`), `speak=off` (optional), `timezone`, `device_mac`.
- **Audio up:** JSON `{"type":"audio","data":"<base64 PCM16, 16 kHz, mono>"}`. **Convert from V1's binary Float32 frames.** Also `audio_end`, `speak {enabled}`, `playback {queuedMs}`, `disconnect`.
- **Heartbeat:** the server sends `{"type":"ping"}` every 20 s. Reply `{"type":"pong"}`; otherwise the session closes after 90 s.
- **Results:** `partial` / `final` `{ sentenceId, text, sourceText, detectedLanguage? }` replace `{ source_text, translation, complete }`. Speech arrives as `audio { sentenceId, data: base64 PCM16 24 kHz }` between `playing_started` and `playing_finished`. Errors: `{type:"error", message, code?, retryAfterMs?}`.
- **Close codes:**

  | Code | Meaning | Action |
  |---|---|---|
  | `4401` | Not authenticated | Re-authenticate |
  | `4402` | The user's plan refused or ended the session | Show the refusal; don't reconnect (§B3.4) |
  | `4500` | Service unavailable / not configured | Show error |
  | `4503` | Server busy or restarting | Reconnect with backoff |

---

## A7. Open and resolved items

### A7.1 Open items: do NOT implement, leave a TODO and report
These have no confirmed V2 equivalent. If the code depends on one, add `TODO(v2-migration): needs manual review — <item>`, keep the app compiling, and report it:

1. LINE sign-in (it uses a redirect flow, not the ID-token call).
2. Client-side firmware model overrides (e.g. G09NBA → Bach): remove them, but report that someone must confirm the production model mapping for the code (§A4.4).

### A7.2 Resolved items: apply these answers
These were open items before. The API team answered them on 2026-10-07, and the answers were checked against the V2 source (`dev`, commit `685fd7a9b`). The V1 `subscription` object was declared deprecated on 2026-11-28. Removing a screen or feature is still a destructive change, so confirm with the user first (core rule 3).

| Item | Answer | Where |
|---|---|---|
| V1 sign-in `subscription` | Deprecated. No V2 mapping: delete it. Plans on V2 are Part B | §A3.2 |
| V1 profile fields | `img` → `image`. The rest are not in V2: drop them | §A3.7 |
| Email-code types `invite`, `email_change` | No V2 use. Delete them | §A3.6 |
| `cloud_token` / `cloud_token_ble` | Generated by the app | §A4.3 |
| `release_directive`, `reserved_by_other`, `RESERVED_BY_OTHER` | No server state. Clear stale bindings over BLE; no reservation | §A4.3, §A5 |
| Factory-reset takeover (`claim: true`) | No customer path. Remove the claim UI | §A4.3 |
| `device_type`, `request_configuration_sn`, `UNSUPPORTED_MODEL` | Drop them. Send `modelCode` | §A4.3 |
| Photo tool acknowledgement | `{ acknowledged: true }` right away; `photo_tool_response` only for the AI photo tool | §A6.1 |
| After the change-email link is clicked | A second link goes to the new address; the session is kept | §A3.6 |
| Change password by email code while signed in | Not available. Use the reset flow | §A3.6 |
| Firmware before bind | Not possible. OTA only after bind | §A4.4 |
| Legacy MBNetwork hosts | Retired | §A4.5 |

---

## A8. Final report format
End the migration with:

```
## V1 → V2 migration report

### App
- AiLENS | partner app | internal tool (OTA tool) · App key: <key, or TODO: ask for it from Subscriptions → Apps>

### Changed
- <file>:<line> — <V1 call/field> → <V2 call/field>

### Removed
- <file>:<line> — <what was removed and why (e.g. refresh flow — no V2 equivalent)>

### Needs manual review
- <file>:<line> — <open item # from §A7.1 / unmapped call> — <what the code depended on>

### Verification
- Build: <pass/fail> · Lint: <pass/fail> · Tests: <pass/fail, counts>
- Checklist items not yet verified: <list>
```

## A9. Common mistakes to avoid
- Migrating sign-in without adding `x-app-key`, or giving a non-AiLENS app the key `ailens`.
- Inventing an app key instead of asking for the one from **Subscriptions → Apps**.
- Sending `x-install-id` from an app other than AiLENS.
- Removing the push token **after** sign-out (it fails with `401`).
- Treating sign-up `token: null` as an error.
- Treating `400 AUTH_INVALID_OTP` as "signed out".
- Storing both the header token and the body token and mixing them.
- Keeping integer ids for devices, users or firmware releases.
- Sending `Idempotency-Key`, `cloud_token` or `claim` to `/v2/devices/bind`.
- Sending the app **version string** to the app update check instead of the integer `build` plus `osVersion`.
- Downloading firmware from a `release.url` older than 15 minutes.
- Sending binary Float32 audio to `/v2/translation/live`.
- Moving a native app to cookies.
- Adding a token-refresh timer.
- Acking a photo tool call only after the image is ready (the server's 10 s tool timeout fires first).
- Sending `photo_tool_response` for `take_photo` (the photo goes to the model).
- Sending a photo message over 1 MB (the socket drops and the call ends).
- Pairing glasses with the UUID `user.id` instead of `glassUserId`.
- Treating `409 DEVICE_CONTENDED` as V1 `reserved_by_other` and waiting before retrying.
- Calling the firmware check before the device is bound.
- Sending `modelCode` as V1's `0215000A` (or `0x000A`, `A`) instead of `000A`.
- Keeping a client-side firmware model override.
- Leaving the change-email `callbackURL` out (the links end on a web page, not in the app).

---

# Part B. Add V2 Subscriptions

The app must already be on V2 (Part A done, or never on V1). Primary source: `references/subscriptions/v2-subscription-integration-guide.md` (cited as "guide §N" below).

## B1. Subscription rules
These add to the core rules (§1).

1. **Always call `POST /v2/me/subscription/check` just before opening the payment sheet.** A refusal means don't open it. This is what stops a user paying twice for the same glasses.
2. **Every purchase carries the account token** from `check`: Apple `appAccountToken`, Google `obfuscatedAccountId`.
3. **Finish the store transaction only after our `200`.** Apple `finish`, Google complete/acknowledge: never before. On any other answer leave it open.
4. **Re-send unfinished purchases on every launch and after sign-in**, and send each purchase only once at a time (an in-flight map by purchase id).
5. **Show the store's price**, never a hard-coded one. `GET /v2/me/plans` has no price.
6. **Name the app at sign-in** (core rule 11). Every app sends `x-app-key`: AiLENS `ailens`, other apps their own key. Only AiLENS sends `x-install-id`.
7. **Name the glasses.** `x-device-id: <device UUID>` on every REST call once glasses are paired. Live sessions use the `device_mac` query param.
8. **A plan is for glasses models, not for one pair.** Keep plan state per pair, reload it when the user switches pairs, and never reuse one pair's plan for another. Match held plans to pairs by `modelId` (guide §11).
9. **Google plan changes use the replace flow** with the old purchase token, when the old purchase is on the phone.
10. **Amounts are strings.** Parse them as big integers. `quota: null` means unlimited, not zero.
11. **Don't auto-reconnect** after Socket.IO `subscription_refused` or WebSocket close `4402`.
12. **Never call staff APIs** (`/v2/admin/subscriptions/*`) or the store webhooks (`/v2/webhooks/*`) from an app.
13. **Never invent set-up values:** app keys, product IDs, base plan IDs, subscription groups. Ask the user; leave a `TODO(v2-subscriptions): needs value — <what>` until you have them. Where each value comes from: admin guide §1.3.
14. **Never put store keys in the app.** The Apple `.p8` and the Google service account JSON belong to our server only: a super-admin uploads them in the ThinkAR portal. If you find one in the codebase, stop and tell the user (it must be revoked).
15. **A third-party billing service** (RevenueCat, Adapty, Qonversion, …) that checks receipts itself doesn't fit this flow: our server must verify every purchase. Don't wire both. Mark it `TODO(v2-subscriptions): needs manual review — third-party billing` and ask.

## B2. Workflow

### Step 1: Find the touchpoints
Search the codebase for these patterns, and list every hit with its file and line:

```
StoreKit           Product.purchase    Transaction        jwsRepresentation  appAccountToken
BillingClient      launchBillingFlow   obfuscatedAccountId  acknowledgePurchase  purchaseToken
expo-iap           react-native-iap    requestPurchase    finishTransaction  getAvailablePurchases
RevenueCat         Purchases.          subscription       entitlement        paywall
isPro              isPremium           quota              plan               x-app-key
x-device-id        x-install-id        me/subscription    me/plans           subscription_refused
service_refused    4402                SUBSCRIPTION_      STORE_             sign-in
```
Also find: the API header builder, every sign-in call, the error parser, the live agent socket and WebSocket close handlers, the paired-device state (its device UUID), and the sign-out function.

Then settle, and ask the user what you can't find:
- **Which app is it, and what is its key?** AiLENS: `ailens`. Any other app: ask the user for the key a super-admin copies from **Subscriptions → Apps** (registered in every environment).
- Which platforms and which store library.
- The product IDs (and Google base plan IDs) for each plan.
- Any client-side gating to remove (ask first, core rule 3).
- **Is the store and portal set-up done?** If not, the code can still be written, but nothing can be bought until the admin guide's steps are done. Say so in the report.

### Step 2: Build, in this order
1. **Configuration:** the app key, in one place (core rule 11).
2. **Sign-in headers:** `x-app-key` on every session-creating call, in every app; `x-install-id` only in AiLENS. Handle `400 APP_KEY_INVALID` as a set-up error (guide §4.1).
3. **Device header:** `x-device-id` from the paired, owned device; none when unpaired (guide §4.2).
4. **Error parser:** add the `SUBSCRIPTION_*`, `STORE_*` and `APP_KEY_INVALID` codes (§B3.5).
5. **Plan and usage state:** `GET /v2/me/subscription` on open, foreground, after purchase or restore, after a refusal, and when the glasses change. Keep it per pair of glasses. Clear it on sign-out (guide §8, §11.4).
6. **Plans screen:** `GET /v2/me/plans` for the glasses in use, filtered to the phone's store, with the store's prices; explain `replaces` and `blocked`. Start a model plan's purchase from those glasses' screen (guide §5, §11.6).
   - **Device-based plans** (only if some plan has `deviceModelIds`): show which plan covers each owned pair, matched by `modelId` from `GET /v2/devices`; explain a held plan that covers none of the user's glasses (it still renews after unbinding); reload on switching pairs (guide §11).
7. **Purchase flow:** check → payment sheet with the account token → send to `/apple` or `/google` → finish after `200` → show `cancelNeeded`. Launch replay and in-flight dedupe (guide §6).
8. **Restore button** (guide §7).
9. **Refusals:** HTTP `SUBSCRIPTION_*`; Socket.IO `subscription_refused` and `service_refused`; WebSocket close `4402` (guide §9). If an SDK hides them, fix it in the SDK.
10. **Manage subscription** link to the store's settings (guide §10.3).
11. **Remove client-side gating** the user agreed to remove.

### Step 3: Verify
- Add tests for the purchase rules: no sheet when `check` refuses; finish only after `200`; nothing finished on `503`; unfinished purchases re-sent on launch; one send per purchase at a time; restore sends at most 20 per store. The store test app's `src/lib/purchase-flow.ts` and its tests are a working model.
- Test the header builder: `x-app-key` on sign-in, `x-device-id` when paired, no `x-install-id` in a partner app.
- Device-based plans: test no glasses, a pair with no model, two pairs of one model, two models, switching pairs and unbinding (guide §11.9).
- Run the project's build, lint and tests. Fix anything you broke.
- Walk through the checklist in guide §13, and list the set-up the user still has to do, from the admin guide (§1.2 lists every step and who does it).

### Step 4: Report
End with the report format in §B4.

## B3. Quick reference

### B3.1 Endpoints (all need the session; send `x-device-id`)
| Call | Body | Answer |
|---|---|---|
| `GET /v2/me/plans` | — | `{ plans: [ { id, code, name, description, billingPeriod, deviceModelIds, replaces, services, apple: { productId, group, blocked } \| null, google: { productId, basePlanId, blocked } \| null } ] }` |
| `GET /v2/me/subscription` | — | `MySubscription`: `{ kind, enforced, deviceId, plan, subscription, services, livePlans, cancelNeeded, reason, unrestrictedWhy, at }` |
| `POST /v2/me/subscription/check` | `{ store, productId, basePlanId? }` | `{ accountToken, replaces }` |
| `POST /v2/me/subscription/apple` | `{ signedTransaction }` (StoreKit 2 JWS) | `MySubscription` |
| `POST /v2/me/subscription/google` | `{ productId, purchaseToken }` | `MySubscription` (the server acknowledges) |
| `POST /v2/me/subscription/restore` | `{ apple: [JWS], google: [{ productId, purchaseToken }] }`, ≤ 20 each | `MySubscription` + `restored: [{ store, result }]`; 10 calls / 15 min |
| `POST /v2/me/subscription/account-token` | — | `{ accountToken }` |

### B3.2 Headers
| Header | Who | When |
|---|---|---|
| `x-app-key` | **Every app** (AiLENS: `ailens`) | Every call that creates a session. Required: the no-key fallback is being removed. Browsers can't send it yet |
| `x-install-id` | **AiLENS only** | Sign-in. A partner app must not send it |
| `x-device-id` | Everyone | Every REST call once glasses are paired. Counts only if the user owns them; bad ids are ignored, never errors |
| `device_mac` (query) | Everyone | Live agent and live translation handshakes |

### B3.3 Plan model
- Services: `agent_live`, `translation_live`, `transcription_live` (milliseconds); `agent_live_tokens` (tokens, only beside `agent_live`); `photo_translate`, `teleprompter`, `ai_photo` (count).
- Reset: `day` = UTC day; `month` = calendar month on the free plan, the month from the purchase on a paid plan.
- A plan is for glasses **models** (`deviceModelIds: []` = every model), never for one pair. At most one held plan per model: a G09 plan and an Ultra plan can both be held; an all-models plan can't be held beside anything.
- Usage: an all-models plan counts the user's own use anywhere; a model plan counts all use on glasses of its models the user owns now (two pairs share one quota; second-hand glasses keep this period's use).
- Glasses with no model (`modelId: null`), or none named, get only all-models plans.
- Plan changes: only to a plan with exactly the same models, in the same store. Anything else overlapping a paid plan is `STORE_PLAN_OVERLAP` until the old plan ends. Buying replaces a staff-given plan.
- Unbinding or selling glasses never ends a plan: it keeps renewing, covers nothing, and isn't in `cancelNeeded`.
- `apple.group` is a key (`all-models` or the sorted model ids), not the App Store group name. Plans with the same key share an App Store group.
- `kind`: `plan`, `blocked` (`reason`), `unrestricted` (`unrestrictedWhy`). `enforced: false`: nothing is refused.
- Status with access: `active`, `grace`, `cancelled` (until `expiresAt`). Without: `on_hold`, `paused`, `expired`, `refunded`.

### B3.4 Refusals
| Channel | Refused or ended | One use refused, call goes on |
|---|---|---|
| HTTP `POST /v2/photo-translations`, `POST /v2/teleprompter/sessions` | `403 SUBSCRIPTION_REQUIRED` / `_EXPIRED` / `_NOT_FOR_DEVICE` / `_QUOTA_REACHED` | — |
| Socket.IO `/live-agent` | `subscription_refused { reason, message }`, then disconnect | `service_refused { service, reason }` |
| `/v2/assistant/live` | Close `4402`, text = reason | `{ type: "service_refused", service, reason }` |
| `/v2/translation/live` | Close `4402`, text = reason | — |

Reasons: `no_subscription`, `subscription_expired`, `plan_not_for_device`, `quota_reached` (also used when a session's service isn't in the plan), and `not_in_plan` (only in `service_refused`). After a refusal: refresh `GET /v2/me/subscription`, show the reset time or the plans, don't retry in a loop. After `service_refused` for `ai_photo`, no photo is taken and no `device_tool_call` arrives; never take it yourself.

### B3.5 Error codes
| Code | HTTP | Where | App action |
|---|---|---|---|
| `APP_KEY_INVALID` | 400 | Sign-in | Set-up error: wrong key or environment |
| `SUBSCRIPTION_REQUIRED` / `_EXPIRED` / `_NOT_FOR_DEVICE` / `_QUOTA_REACHED` | 403 | Metered requests | Message per reason; offer plans |
| `STORE_PLAN_OVERLAP` | 409 | `check` | Don't open the sheet; point to the current plan |
| `STORE_SANDBOX_CONFLICT` | 409 | `check` | A test purchase would replace a real plan |
| `STORE_PLAN_NOT_FOR_DEVICE` | 403 | `check`, purchase | Connect the glasses the plan is for |
| `STORE_PRODUCT_UNKNOWN` | 422 | `check`, purchase, account token | Set-up error: product not on a plan |
| `STORE_PURCHASE_INVALID` | 422 | Purchase | Don't finish; generic error |
| `STORE_PURCHASE_OTHER_ACCOUNT` | 409 | Purchase | "Sign in with the account that bought it"; don't finish |
| `STORE_UNAVAILABLE` | 503 | Purchase, restore | Don't finish; retry later |
| `RATE_LIMITED` | 429 | Restore | Honor `retry-after` |

### B3.6 Common mistakes
- Opening the payment sheet without `check`, or buying without the account token.
- Finishing or acknowledging before our `200`, or after a `503`.
- Not re-sending unfinished purchases on launch; sending one purchase twice at once.
- A hard-coded price.
- Amounts as JS numbers; `quota: null` read as zero.
- Any app without `x-app-key` (today its users silently get AiLENS's plans; later sign-in fails), or an app other than AiLENS with `x-install-id` (it signs users out of AiLENS).
- No `x-device-id`, so model-only plans never show and `STORE_PLAN_NOT_FOR_DEVICE` appears.
- Treating a plan as tied to one pair, or reusing one pair's plan state for another.
- Showing `apple.group` as the App Store group's name.
- A Google plan change without the replace flow (the user pays twice).
- Reconnecting after `subscription_refused` or `4402`.
- Gating features on the phone instead of handling the server's refusal.
- Keeping the last user's plan after sign-out.
- Porting the V1 `subscription` object.

## B4. Final report format
End with:

```
## V2 subscriptions report

### App
- AiLENS | partner app | internal tool · App key: <key, or TODO> · Platforms: <iOS/Android> · Store library: <name>

### Added / changed
- <file>:<line> — <what> (e.g. x-app-key on sign-in, check before payment sheet, 4402 handling)

### Removed
- <file>:<line> — <what and why> (e.g. client-side gating, x-install-id in a partner app)

### Needs a value or manual review
- <file>:<line> — <TODO(v2-subscriptions) item> — <what is missing>

### Set-up still to do (admin guide)
- <e.g. App Store Server Notifications v2 URLs (admin guide §3.6), service account invited in Play Console (§5.4), plans published in the portal (§6.6)>

### Verification
- Build: <pass/fail> · Lint: <pass/fail> · Tests: <pass/fail, counts>
- Checklist items not yet verified (guide §13): <list>
```
