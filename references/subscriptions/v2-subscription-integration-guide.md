# V2 Subscription Integration Guide

How to add ThinkAR plans and subscriptions to an app that already uses API V2: AiLENS, or a partner's glasses app. It covers signing in for the right app, selling plans through the App Store and Google Play, showing what the user has left, and handling the server's refusals.

The store and portal set-up (store products, keys, notifications, plans) is in the **V2 Subscription Admin Guide**.

---

## 1. Introduction

### 1.1 Who decides what
| The server | Your app |
|---|---|
| Holds the plans, their services and limits | Shows the plans and the store's prices |
| Decides which plan is in force, and what is used and left | Shows that, from `GET /v2/me/subscription` |
| Refuses or ends a session or call when the plan says no | Shows a message for the refusal code |
| Checks every purchase with the store and saves it | Opens the store's payment sheet and sends the purchase to us |
| Hears renewals, failed payments, cancellations and refunds from the stores | Nothing: no polling, no client timers |

**The rule that matters most: never decide access on the phone.** Don't hide a feature or block a call from a cached plan, a local timer or a store receipt. Call the feature; the server answers.

### 1.2 The purchase in one picture
```
1. Check            2. Pay                 3. Send to us           4. Finish
POST …/check   →    store payment sheet →  POST …/apple|google  →  finish the transaction
(OK + token)        (with the token)       (we verify and save)    (only after our OK)
```
After that, the stores tell our server about renewals, failed payments, cancellations and refunds directly.

---

## 2. How plans work

### 2.1 Apps and app keys
- Every app that signs users in is an **app** on our server, with its own plans: AiLENS, each partner app, and internal tools such as the OTA tool. An app is named by its **app key**.
- **Every app sends its key** at sign-in (§4.1). AiLENS's key is `ailens`. Other apps get theirs from a ThinkAR super-admin.
- A partner app's users count against **its** plans, not AiLENS's.
- The key is fixed when the session is created (§4.1). Requests after sign-in can't change it.

### 2.2 Plans
| Kind | Where it comes from | `store` value |
|---|---|---|
| **Free plan** | The app's default plan. Nobody buys it. No subscription row exists; a user without a plan is on it | (none: `subscription` is `null`) |
| **Paid plan** | Bought in the App Store or Google Play | `apple` / `google` |
| **Staff-given plan** | Assigned by our staff in the portal | `manual` |

- A plan is for a **glasses model**, never for one particular pair. It covers **every model** (`deviceModelIds: []`) or only **some models**. A model-only plan applies only on glasses of those models that the user **owns**.
- A user can hold **one plan per glasses model** in an app, for example a G09 plan beside an Ultra plan. Two plans that share a model overlap and can't both be held. A plan for every model overlaps all of them.
- An app can have one free plan for every model, plus one per model.
- Device-based plans in full: §11.

### 2.3 Services, units and quotas
A plan lists the services it includes, each with a quota (or unlimited) and a reset period. A service the plan leaves out is **not included**.

| Service code | What it meters | Unit |
|---|---|---|
| `agent_live` | Live AI agent call time | milliseconds |
| `agent_live_tokens` | Live agent model tokens: a second limit beside `agent_live`, never on its own. Left out of a plan, it sets no limit | tokens |
| `translation_live` | Live translation time | milliseconds |
| `transcription_live` | Live transcription time | milliseconds |
| `photo_translate` | Photo translations | count |
| `teleprompter` | Teleprompter sessions | count |
| `ai_photo` | AI photos taken during a live agent call | count |

- **Amounts are strings** (`"600000"`) because they can pass 2^53. Parse them as big integers or decimals; don't use a JS `number` for math near the limit.
- **Time is in milliseconds.** Show minutes: round only when you display.
- **Reset period:** `day` is a UTC day. `month` is the calendar month (UTC) on the free plan, and the month from the purchase moment on a paid plan.
- **Active time:** live time counts while the call or session is really running, not while it is idle or reconnecting.

### 2.4 Which plan is in force
The server answers "what may this user use, in this app, on these glasses, right now" in five steps:
1. **Which glasses?** The glasses' model counts only if the user owns them (§4.2). Otherwise: no glasses.
2. **Is the app set up?** If the app is unknown, switched off, or has no published plan, **nothing is limited** (`kind: "unrestricted"`). If the app's limits are switched off (`enforced: false`), the numbers are worked out but nothing is refused.
3. **A paid or staff-given plan that hasn't ended and covers these glasses?** That plan.
4. **Otherwise the free plan:** this model's first, then the all-models one.
5. **None:** blocked, with a reason (`no_subscription`, `subscription_expired` or `plan_not_for_device`). With a plan: is there quota left in this day or month?

### 2.5 Subscription status
| `status` | Access? | Meaning |
|---|---|---|
| `active` | Yes | Paid and current |
| `grace` | Yes | The store is retrying a failed payment. Access continues, even past `expiresAt` |
| `cancelled` | Yes, until `expiresAt` | The user turned off renewal. It still counts as their plan |
| `on_hold` | **No** | The payment failed and the store gave up retrying for now |
| `paused` | **No** | Paused by the user (Google) |
| `expired` | No | Ended |
| `refunded` | No | Refunded |

`autoRenew` says whether the store renews at `expiresAt`. It is always `false` for a staff-given plan.

---

## 3. Before You Start

### 3.1 What your admin sets up first
Your app can't sell anything until the store and portal set-up is done. Your store admin and the ThinkAR super-admin do it, following the **V2 Subscription Admin Guide**:
- **App Store Connect:** the subscription groups (one per glasses model, plus one for all-models plans) and products, Family Sharing off, the In-App Purchase key, and the App Store Server Notifications URLs.
- **Play Console:** the subscriptions and base plans, our service account invited, and the real-time notifications topic.
- **ThinkAR portal:** the app registered, both store keys uploaded, the store connection showing Connected, and the plans published.

Two things need you: **a build with the store library** for Play Console (Google enables subscriptions only after one is uploaded), and **a separate test app** (its own bundle ID and package) for dev, QA and staging.

### 3.2 What you get from your admin (per environment)
| Item | Notes |
|---|---|
| API base URL | `https://<host>`; REST under `/v2` |
| App key | Every app. AiLENS: `ailens`. Other apps: the key from **Subscriptions → Apps** in the portal (§4.1) |
| Each plan's code and store products | `GET /v2/me/plans` returns them too |

A product that isn't on a published plan is refused with `STORE_PRODUCT_UNKNOWN`. Ask your admin to add it.

### 3.3 Which store environments each server takes
| Our environment | Accepts |
|---|---|
| Production | App Store / Play **production and sandbox** purchases (sandbox for Apple's reviewers) |
| Every other environment (dev, QA, staging) | **Sandbox only.** Real money never lands on a test server |

A sandbox purchase that would end or replace a real (production) plan is refused with `STORE_SANDBOX_CONFLICT`.

### 3.4 Libraries
- React Native / Expo: `expo-iap` (used by the store test app). It wraps StoreKit 2 and Play Billing.
- Native iOS: StoreKit 2. Native Android: Google Play Billing Library.
- You don't need any server-side store library: our server does every store call.

---

## 4. Step 1: Sign In for the Right App, and Name the Glasses

### 4.1 `x-app-key` on sign-in
Send the header on **every call that creates a session**: email sign-in, social sign-in, email-code sign-in, and the sign-up verification call (which signs the user in).

```http
POST /v2/auth/sign-in/email
Content-Type: application/json
x-app-key: <your app key>

{ "email": "user@example.com", "password": "…" }
```

| App | What to send |
|---|---|
| **AiLENS** | `x-app-key: ailens` |
| **Partner app** | `x-app-key: <its key>` |
| **Internal tool** (e.g. the OTA tool) | `x-app-key: <its key>` |

**Every app must send it.** Today a sign-in with no key still counts as AiLENS, but that fallback is being removed. After that, a sign-in without `x-app-key` is refused. Don't rely on the fallback: add the key now.

**Getting the key:**
1. A ThinkAR super-admin opens the portal → **Subscriptions** → **Apps** → **Register app** (admin guide §6.1), enters the app's name, and saves. AiLENS is already registered.
2. They copy the app's **Key** (filled in from the name, fixed once saved) and give it to the developer, or to the coding agent doing the work.
3. Keep it in the app's configuration, in one place. Use the same key in every environment, but the app must be registered in **each** environment's portal: a key that isn't registered there refuses every sign-in.

- The key is saved with the session and used for every later request. You may send it on other calls too (the store test app does), but only the sign-in counts.
- **An unknown key refuses the sign-in** with `400 APP_KEY_INVALID`, and no session is created. It's a set-up error: check the key and the environment. Never show it to the user as a password problem.
- **Changing the key needs a new sign-in.** An existing session keeps its app.
- **A missing key is a bug, even before the fallback goes.** Today the user signs in fine but counts as AiLENS and gets AiLENS's plans; later the sign-in fails. Test it (§12).
- **Browsers can't send it yet** (it isn't on the CORS allowlist), so a browser session counts as AiLENS. Before the fallback is removed, the API must allow the header for browser apps; ask the API team if you build one.

**`x-install-id`:**
- **AiLENS:** keep sending it on sign-in (one phone per account).
- **Every other app (partner apps, internal tools): don't send it.** AiLENS uses it to sign out the user's other phones, and it is not kept apart per app: your sign-in would sign the user out of AiLENS.

### 4.2 Naming the glasses
Plans can depend on the glasses model, so the server needs to know which glasses the user is using.

| Channel | How to name the glasses |
|---|---|
| REST (`/v2/...`) | `x-device-id: <device UUID>` on **every** call once glasses are paired. The id is `id` from `GET /v2/devices` or the bind response |
| Live agent (Socket.IO and `/v2/assistant/live`) | The `device_mac` handshake query param |
| Live translation (`/v2/translation/live`) | The `device_mac` query param |

- The glasses count **only if the signed-in user owns them** (they appear in `GET /v2/devices`).
- An id that is missing, malformed, unknown or someone else's means "no glasses". It is **never an error**: the request goes on, and only all-models plans apply. So a missing header shows up as the wrong plan, not as a failure.
- No glasses paired: send no header. The user still gets the all-models plans.

```ts
// One place builds the headers for every API call.
headers.set("Authorization", `Bearer ${sessionToken}`);
if (pairedDeviceId) headers.set("x-device-id", pairedDeviceId);
```

---

## 5. Step 2: Show the Plans

`GET /v2/me/plans` (with `x-device-id`) returns the plans this user can buy, in this app, on these glasses: that model's plans plus the all-models plans. Without `x-device-id`, only the all-models plans.

```json
{
  "plans": [
    {
      "id": "6a0d…",
      "code": "pro_monthly",
      "name": "Pro",
      "description": "More agent time",
      "billingPeriod": "month",
      "deviceModelIds": [],
      "replaces": [],
      "services": [
        { "code": "agent_live", "quota": "36000000", "resetPeriod": "month", "unit": "milliseconds" },
        { "code": "ai_photo",   "quota": null,       "resetPeriod": "day",   "unit": "count" }
      ],
      "apple":  { "productId": "com.partner.pro.monthly", "group": "all-models", "blocked": null },
      "google": { "productId": "pro", "basePlanId": "monthly", "blocked": null }
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `billingPeriod` | `none`, `month` or `year` |
| `deviceModelIds` | The glasses models it is for (the `modelId` values from `GET /v2/devices`). Empty: every model |
| `services[].quota` | `null`: unlimited. A string amount in the service's unit |
| `replaces` | The plans the user holds now that buying this one would end. Say so before they buy |
| `apple` / `google` | `null`: not sold in that store. Show only the plans sold in the phone's store |
| `apple.group` | **Not the App Store group's name.** A key the server builds from the plan's models: `"all-models"`, or the model ids sorted and joined with commas. Plans with the same key must be in the same App Store subscription group, and plans with different keys in different groups (admin guide §3.3). The app doesn't need it to buy |
| `google.basePlanId` | The base plan to buy inside the product |
| `apple.blocked` / `google.blocked` | Set when buying would be refused: `STORE_PLAN_OVERLAP` or `STORE_SANDBOX_CONFLICT`. Show why and don't offer the Buy button |

- **There is no price in our answer.** Fetch the price from the store and show the store's localized string (Apple `displayPrice`; Google: the base plan offer's price). Never hard-code a price.
- The free plan isn't for sale, so it isn't listed. Show the user's current plan from `GET /v2/me/subscription` (§8).

```ts
// expo-iap: the store's own price for each product.
const products = await fetchProducts({ skus: plans.map((p) => p.apple!.productId), type: "subs" });
const price = Object.fromEntries(products.map((p) => [p.id, p.displayPrice]));
```

Google sells a base plan inside a product. Pick the offer whose base plan id is `google.basePlanId` and that has an offer token; prefer the plain base plan (offer id equal to the base plan id) over promotional offers.

---

## 6. Step 3: Buy

### 6.1 Check, just before the payment sheet
**Always call this before opening the payment sheet.** It is what stops a user paying twice for the same glasses.

```http
POST /v2/me/subscription/check
x-device-id: <device UUID>

{ "store": "apple", "productId": "com.partner.pro.monthly" }
```
Google adds `"basePlanId": "monthly"`.

| Answer | What to do |
|---|---|
| `200 { accountToken, replaces }` | Open the payment sheet with `accountToken` (§6.2). `replaces` lists the plans it would end |
| `409 STORE_PLAN_OVERLAP` | The user already pays for a plan that shares a glasses model with this one, and it isn't the same store subscription (different models, or the other store; §10.2). **Don't open the sheet.** Point them to their current plan |
| `409 STORE_SANDBOX_CONFLICT` | A test purchase would replace a real plan. Don't open the sheet |
| `403 STORE_PLAN_NOT_FOR_DEVICE` | A one-model plan, and these aren't that model's glasses (or no glasses were named). Ask them to connect the right glasses |
| `422 STORE_PRODUCT_UNKNOWN` | No plan sells this product in your app. A set-up error: check the product ID with us |

`POST /v2/me/subscription/account-token` returns the same `{ accountToken }` on its own, if you need it outside a purchase. It is made on the first call and stays the same after that for this user in this app.

### 6.2 Open the payment sheet with the account token
The account token ties the purchase to the user's account in our system. **Every purchase must carry it.**

| Store | Where the token goes |
|---|---|
| Apple | `appAccountToken` |
| Google | `obfuscatedAccountId` |

```ts
// expo-iap, Apple
await requestPurchase({
  request: { apple: { sku: plan.apple.productId, appAccountToken: accountToken } },
  type: "subs",
});
```

```ts
// expo-iap, Google
await requestPurchase({
  request: {
    google: {
      skus: [plan.google.productId],
      obfuscatedAccountId: accountToken,
      subscriptionOffers: [{ sku: plan.google.productId, offerToken }],
      // Changing plans for the same glasses: replace the old subscription (§9.2).
      ...(old ? {
        purchaseToken: old.purchaseToken,
        subscriptionProductReplacementParams: {
          oldProductId: old.productId,
          replacementMode: "with-time-proration",
        },
      } : {}),
    },
  },
  type: "subs",
});
```

Native equivalents:
- **StoreKit 2:** `try await product.purchase(options: [.appAccountToken(UUID(uuidString: accountToken)!)])`.
- **Play Billing:** `BillingFlowParams.newBuilder().setObfuscatedAccountId(accountToken)`, with the base plan's `offerToken` in `ProductDetailsParams`. For a plan change, add `SubscriptionUpdateParams` with the old purchase token and a replacement mode.

The result of the sheet arrives later, through the store's purchase listener. Handle it in step 6.3.

### 6.3 Send the purchase to us
| Store | Call | Body |
|---|---|---|
| Apple | `POST /v2/me/subscription/apple` | `{ "signedTransaction": "<JWS>" }`: StoreKit 2's signed transaction (`expo-iap`: `purchase.purchaseToken` on iOS; StoreKit: `VerificationResult.jwsRepresentation`) |
| Google | `POST /v2/me/subscription/google` | `{ "productId": "pro", "purchaseToken": "<token>" }` |

Send `x-device-id` here too.

- We read every purchase fresh from the store with our own credentials. What the phone sends only names it.
- **Google: we acknowledge it for you.** Google refunds a purchase left unacknowledged for three days.
- **A paid purchase is never refused for overlap.** It is saved. If it ends an older plan that the store may still charge for, that plan shows in `cancelNeeded` (§6.5).
- Skip a Google purchase whose state is still `pending` (a slow payment): send it once it's paid.

| Answer | What to do |
|---|---|
| `200` (body: the same shape as `GET /v2/me/subscription`) | Saved. **Now finish the transaction** (§6.4) and show the new plan from the body |
| `503 STORE_UNAVAILABLE` | The store didn't answer us. **Don't finish.** Try again later; the store keeps the purchase for you |
| `422 STORE_PURCHASE_INVALID` | The store says it isn't real, or isn't for your app. **Don't finish.** Show a generic error |
| `409 STORE_PURCHASE_OTHER_ACCOUNT` | Another account bought it. "Sign in with the account that bought it." We never say which account. Don't finish |
| `403 STORE_PLAN_NOT_FOR_DEVICE` | A one-model plan without those glasses. Ask them to connect the glasses the plan is for, then send it again |
| `422 STORE_PRODUCT_UNKNOWN` | No plan sells this product in your app. A set-up error |

### 6.4 Finish only after our OK
- **Apple:** `finishTransaction` (StoreKit: `await transaction.finish()`) only after `200`.
- **Google:** let it complete only after `200`. With `expo-iap`, `finishTransaction({ purchase, isConsumable: false })` after our OK is fine; never acknowledge before it.
- Anything other than `200` leaves the transaction open, so the store hands it to you again on the next launch and nothing paid for is lost.

**On every launch (and after sign-in), send the unfinished purchases again:**
- Apple: the pending transactions (`expo-iap`: `getPendingTransactionsIOS()`).
- Google: purchases not acknowledged yet (`isAcknowledgedAndroid === false`).

**Send each purchase once.** The purchase listener and the launch replay can see the same purchase at the same time. Keep an in-flight map by purchase id.

```ts
const inFlight = new Map<string, Promise<SaveResult>>();

async function save(purchase: StorePurchase) {
  const running = inFlight.get(purchase.id);
  if (running) return running;
  const sending = send(purchase).finally(() => inFlight.delete(purchase.id));
  inFlight.set(purchase.id, sending);
  return sending;
}

async function send(purchase: StorePurchase) {
  const result = store === "apple"
    ? await api.post("/v2/me/subscription/apple", { signedTransaction: purchase.token })
    : await api.post("/v2/me/subscription/google", { productId: purchase.productId, purchaseToken: purchase.token });
  if (!result.ok) return { kind: "refused", code: result.code };   // leave it open
  await finishTransaction({ purchase: purchase.raw, isConsumable: false });
  return { kind: "saved", data: result.data };
}
```

### 6.5 Ask the user to cancel an old plan
If `cancelNeeded` in our answer isn't empty, the user may still be charged for an older plan that a newer one replaced (for example, a second paid plan for the same glasses model got through in the other store). For a Google plan our server also asks Google to stop renewing it; an Apple plan only the user can cancel. For each item:
- Show its `name` and the store (`apple` → "App Store", `google` → "Google Play").
- Link to that store's subscription settings (`expo-iap`: `showManageSubscriptionsIOS()`; Google: `deepLinkToSubscriptions({ packageNameAndroid, skuAndroid })`).

It is empty almost always.

---

## 7. Step 4: Restore Purchases

Give the user a **Restore** button. It sends the purchases the store holds on this phone to us.

```http
POST /v2/me/subscription/restore

{ "apple": ["<JWS>", "…"], "google": [{ "productId": "pro", "purchaseToken": "…" }] }
```
- At most **20 per store**. Sync with the store first (`expo-iap`: `restorePurchases()`, then `getAvailablePurchases()`).
- **Rate limit: 10 calls per 15 minutes per user**, counted whether or not they succeed → `429 RATE_LIMITED` (honor `retry-after`). Restore on a button press, not on every launch: the launch replay (§6.4) covers unfinished purchases.
- `503 STORE_UNAVAILABLE`: retry. Anything already saved is saved again unchanged.

The answer is the `GET /v2/me/subscription` shape plus `restored`, one entry per purchase sent, Apple's first, then Google's:

| `restored[].result` | Meaning | What to show |
|---|---|---|
| `restored` | It's this user's now (or already was) | The plan |
| `other_account` | Another account owns it | "Sign in with the account that bought it" |
| `ignored` | Not one we serve: Family Sharing, or not paid yet | Nothing, or "nothing to restore" |
| `invalid` | The store says it isn't real or isn't for this app | Generic error |
| `product_unknown` | No plan sells it in this app | Generic error |

A purchase with no account in our system, or whose account was deleted, becomes the restoring user's. One held by another account stays there.

---

## 8. Step 5: Show the User's Plan and Usage

`GET /v2/me/subscription` (with `x-device-id`) answers for the app the user signed in with and the glasses named.

**Call it:** when the app opens or comes to the foreground, after a purchase or restore (the purchase calls already return it), after any refusal (§9), and when the user changes glasses.

```json
{
  "at": "2026-11-28T09:00:00.000Z",
  "kind": "plan",
  "enforced": true,
  "deviceId": "3f2c…",
  "plan": { "id": "6a0d…", "code": "pro_monthly", "name": "Pro", "isDefaultFree": false, "deviceModelIds": [] },
  "subscription": {
    "id": "b81e…", "status": "active",
    "startedAt": "2026-11-03T10:15:00.000Z", "expiresAt": "2026-12-03T10:15:00.000Z",
    "monthStart": "2026-11-03T10:15:00.000Z", "monthEnd": "2026-12-03T10:15:00.000Z"
  },
  "services": [
    { "code": "agent_live", "unit": "milliseconds", "resetPeriod": "month",
      "quota": "36000000", "used": "5400000", "left": "30600000",
      "windowStart": "2026-11-03T10:15:00.000Z", "windowEnd": "2026-12-03T10:15:00.000Z" }
  ],
  "livePlans": [
    { "subscriptionId": "b81e…", "planId": "6a0d…", "code": "pro_monthly", "name": "Pro", "store": "apple",
      "status": "active", "autoRenew": true, "startedAt": "…", "expiresAt": "…", "deviceModelIds": [], "inUse": true }
  ],
  "cancelNeeded": [],
  "reason": null,
  "unrestrictedWhy": null
}
```

| Field | Meaning |
|---|---|
| `kind` | `plan`: a plan applies (paid, staff-given or free). `blocked`: no plan applies; see `reason`. `unrestricted`: the app has no limits set up; see `unrestrictedWhy` |
| `enforced` | `false` while the app's limits are switched off: numbers are shown, nothing is refused |
| `deviceId` | The glasses answered for: your `x-device-id` when the user owns them, else `null` (only all-models plans apply) |
| `plan` | The plan in force for these glasses. `isDefaultFree: true` is the free plan |
| `subscription` | The held plan in force, with its quota month (`monthStart`, `monthEnd`). Renewal date: `expiresAt`. `null` on the free plan |
| `services[]` | Per service: `used`, `left` and `quota` (`null` = unlimited) in the current window (`windowStart` inclusive, `windowEnd` exclusive) |
| `livePlans[]` | Every plan the user holds now in this app, at most one per glasses model, whatever glasses are named. `inUse` marks the one in force for the glasses named. Empty: the free plan |
| `cancelNeeded[]` | §6.5 |
| `reason` | When `kind` is `blocked`: `no_subscription`, `subscription_expired` or `plan_not_for_device` |
| `unrestrictedWhy` | When `kind` is `unrestricted`: `app_not_found`, `app_inactive` or `no_published_plans` |

- A service missing from `services` is **not in the plan**.
- Show time in minutes: `Math.floor(Number(BigInt(left) / 60000n))`.
- Show when it resets from `windowEnd`, in the user's time zone.
- **Show it; don't enforce it.** Numbers can be up to about a minute behind a running call. The server refuses at the right moment (§9).

---

## 9. Step 6: Handle the Server's Refusals

The plan is checked when a session or metered request starts, and again every 30 seconds while a live session runs. A live call can run up to about a minute past its limit before it ends.

### 9.1 Refusal reasons
| `reason` | Meaning | Suggested message |
|---|---|---|
| `no_subscription` | No plan applies | "Please subscribe to use this." |
| `subscription_expired` | The user's plan ended | "Your subscription has expired. Please renew it." |
| `plan_not_for_device` | The user's plan is for other glasses | "Your plan doesn't cover these glasses." |
| `quota_reached` | Used up for this day or month, **or** the service isn't in the plan (on session start) | "You've used your limit." |
| `not_in_plan` | Only in `service_refused` (one use inside a call): the plan leaves this service out | "Your plan doesn't include this." |

Show your own localized text for the reason. Socket.IO also sends an English `message`.

**After any refusal:** refresh `GET /v2/me/subscription`, show when it resets (`windowEnd`) or offer the plans. **Don't retry in a loop:** the answer won't change until the plan or the window does.

### 9.2 HTTP requests
Metered HTTP requests answer `403` with one code per reason:

| Code | Reason |
|---|---|
| `SUBSCRIPTION_REQUIRED` | `no_subscription` |
| `SUBSCRIPTION_EXPIRED` | `subscription_expired` |
| `SUBSCRIPTION_NOT_FOR_DEVICE` | `plan_not_for_device` |
| `SUBSCRIPTION_QUOTA_REACHED` | `quota_reached` |

| Endpoint | Service |
|---|---|
| `POST /v2/photo-translations` | `photo_translate` |
| `POST /v2/teleprompter/sessions` | `teleprompter` |

A refused request is not counted and writes nothing.

### 9.3 Live agent: Socket.IO `/live-agent`
- **Refused at the start, or ended at the limit:** the server emits **`subscription_refused`** `{ reason, message }` and then disconnects. **Don't auto-reconnect** after it: treat it like a hang-up, then show the refusal.
- **One use refused, call goes on:** **`service_refused`** `{ service, reason }`. Today that's only `service: "ai_photo"`. No `device_tool_call` reaches the app for that photo and no photo is taken; the agent tells the user in their own language. Show a small hint or ignore it. Never take the photo yourself.

```ts
socket.on("subscription_refused", ({ reason }) => {
  endCall({ reconnect: false });
  showRefusal(reason);
  refreshMySubscription();
});
socket.on("service_refused", ({ service, reason }) => showHint(service, reason));
```

### 9.4 Raw WebSockets: `/v2/assistant/live` and `/v2/translation/live`
- **Close code `4402`**, with the reason (`quota_reached`, …) as the close text. It's used both when the session is refused at the start (it closes right after opening) and when it ends at the limit.
- Don't reconnect on `4402`. Show the refusal.
- On `/v2/assistant/live`, a refused AI photo arrives as `{ "type": "service_refused", "service": "ai_photo", "reason": "…" }` and the call goes on.

| Close code | Meaning | Action |
|---|---|---|
| `4401` | Not authenticated | Re-authenticate |
| `4402` | **The plan refused or ended the session** | Show the refusal; no reconnect |
| `4500` | Service unavailable / not configured | Show error |
| `4503` | Server busy or restarting | Reconnect with backoff |

### 9.5 SDK note
If your app uses the ThinkAR SDK for live sessions, make sure the refusal (the event or close code, and its reason) reaches your UI. An SDK that turns it into a generic "disconnected" hides why the call ended.

---

## 10. Plan Changes, Renewals and Cancellation

### 10.1 What the server handles
Renewals, failed payments (`grace`, `on_hold`), cancellations, pauses, refunds and expiries reach our server from the stores. Your app doesn't track them. Refresh `GET /v2/me/subscription` on foreground and you'll see the result.

### 10.2 Changing plans
A paid plan can be swapped **only for a plan with exactly the same glasses models, in the same store**. That's one store subscription changing plan:
- **Apple:** plans with the same models are in one subscription group (the same `apple.group`). Buying another plan in the group upgrades or downgrades in place. Use the normal flow (§6).
- **Google:** two plans are two separate subscriptions. When `check` says `replaces` isn't empty and the old purchase is on this phone, **use Google's replace flow** with the old purchase token (§6.2), so Google ends the old one. A second, separate subscription would be charged as well. If the old purchase isn't on this phone (another Google account), buy plainly: our server cancels the old Google plan.

`check` refuses every other change that overlaps a paid plan with `STORE_PLAN_OVERLAP`:
- a G09-only plan to an all-models plan, or the other way round (the models differ)
- a plan with the same models, bought in the other store

For these, the user cancels the old plan in its store and buys the new one once it has ended (`expiresAt`). A **staff-given** plan never blocks a purchase: buying a paid plan replaces it. If an overlap still gets through, the older plan shows in `cancelNeeded` (§6.5).

### 10.3 Cancelling
Users cancel in the store's subscription settings. Give them a **Manage subscription** link (`showManageSubscriptionsIOS()` / `deepLinkToSubscriptions`). A cancelled plan works until `expiresAt`.

### 10.4 Sign-out and account switch
- Clear the cached plan and usage on sign-out: they belong to that user.
- Store purchases belong to the store account on the phone, not to our user. A purchase made for one of our accounts is refused for another (`STORE_PURCHASE_OTHER_ACCOUNT`, or `other_account` on restore).

---

## 11. Device-Based Plans

A plan can be limited to one or more **glasses models**. This section is everything an app needs for that. If every plan in your app is for all models, you only need §11.2.

### 11.1 How a plan covers glasses
A plan belongs to a **glasses model**, never to one particular pair. The subscription has no device on it.

| | All-models plan (`deviceModelIds: []`) | Model plan (`deviceModelIds: ["<model id>", …]`) |
|---|---|---|
| Covers | Any glasses, and no glasses at all | Only glasses of those models that the user owns |
| Whose use counts toward it | The user's own use, on any glasses or none | **All** use on glasses of those models that the user owns now, by anyone (§11.3) |
| Several pairs | One quota for everything | Two G09 pairs share one G09 quota |
| Can be held beside | Nothing: it overlaps every other plan | Plans for other models (a G09 plan beside an Ultra plan) |

- At most one paid or staff-given plan per model, so a pair of glasses is covered by at most one held plan.
- An app can also have free plans per model (§11.8).

### 11.2 Which glasses the server uses
| Channel | How you name them |
|---|---|
| REST | `x-device-id: <device id>`, the `id` from `GET /v2/devices` |
| Live agent, live translation | The `device_mac` query param |

- The glasses count only if **the signed-in user owns them** (they're in `GET /v2/devices`). Otherwise they're treated as no glasses, never as an error.
- **No glasses** (none named, or not owned): only all-models plans apply, and only all-models plans are offered.
- **Glasses without a model** (`modelId: null` in `GET /v2/devices`): the same as no glasses. Staff set the model; a bind sets it from `modelCode` only when it matches a known model.

### 11.3 Usage follows the glasses
- A **model plan** counts all use on glasses of its models that the user owns **now**, whoever used them. So:
  - two pairs of the same model share one quota;
  - glasses bought second-hand keep this period's use: the new owner gets only what's left until the window resets.
- An **all-models plan** (and the all-models free plan) counts the user's own use, on any glasses.
- `GET /v2/me/subscription` already does this math. Show `used` and `left`; never add use up on the phone.

### 11.4 Several glasses, and switching between them
The plan in force depends on the glasses. Keep the plan state **per pair**, and when the user switches glasses:
1. Put the new pair's id in `x-device-id`.
2. Reload `GET /v2/me/subscription` and `GET /v2/me/plans` for that pair.
3. Start new live sessions with the new pair's `device_mac`. A running session keeps the glasses it started with.

Don't reuse one pair's plan or plans list for another pair: a model plan can apply on one and not the other.

```ts
// One plan state per pair: keyed by device id ("none" when no glasses).
async function loadPlanFor(deviceId: string | null) {
  api.setDeviceId(deviceId);                       // the header builder sends x-device-id
  const [mine, offers] = await Promise.all([
    api.get("/v2/me/subscription"),
    api.get("/v2/me/plans"),
  ]);
  planState.set(deviceId ?? "none", { mine, offers });
}
```

### 11.5 Showing which plan covers which glasses
`livePlans` lists every plan the user holds, whatever glasses you named. To show the plan for each pair the user owns:

```ts
const { devices } = await api.get("/v2/devices", { query: { limit: 100 } });
const { livePlans } = await api.get("/v2/me/subscription");

const covers = (plan: LivePlan, device: Device) =>
  plan.deviceModelIds.length === 0 ||
  (device.modelId !== null && plan.deviceModelIds.includes(device.modelId));

// At most one held plan covers a pair (plans that share a model can't both be held).
const planForPair = (device: Device) => livePlans.find((p) => covers(p, device)) ?? null;
// No held plan: the pair is on the free plan (call GET /v2/me/subscription with its x-device-id to see which).
```

- `inUse: true` marks the plan in force for the glasses in `x-device-id`. It doesn't tell you about other pairs.
- **There's no public endpoint for model names.** Name the glasses your own way (the device `name`, or your own names for `modelCode`), and show a plan's models as "for your G09 glasses" rather than as ids.
- A held model plan that covers **none** of the user's glasses (§11.7): show it on its own, with "No glasses of this model" and a **Manage subscription** link.

### 11.6 Buying a model plan
- **The glasses must be paired, owned and named** in `x-device-id`, on `GET /v2/me/plans`, on `check`, and on the purchase call (`/apple` or `/google`). Otherwise the answer is `STORE_PLAN_NOT_FOR_DEVICE`.
- `GET /v2/me/plans` already lists only what these glasses can take: that model's plans and the all-models plans. Without glasses, only all-models plans.
- Start the purchase from the screen of the glasses it's for, so the right `x-device-id` is sent all the way through.
- Changing plans follows §10.2: only the same models, in the same store. Moving between a model plan and an all-models plan needs the old one cancelled and ended first.

### 11.7 When glasses are removed or sold
- Unbinding glasses (by the user, by staff, or by a factory reset) **doesn't touch the subscription**. A model plan stays live and the store keeps renewing it.
- While the user owns no glasses of its models, it covers nothing: it's in `livePlans`, never `inUse`, and **not** in `cancelNeeded`.
- Tell the user, and offer **Manage subscription** (§10.3) so they can cancel it in the store.
- If they bind glasses of that model again (a new pair, or the same one), the plan applies again straight away.

### 11.8 Free plans per model
- An app has at most one free plan for all models, plus at most one free plan per model (no two per-model free plans share a model).
- With no paid or staff-given plan, a pair gets its model's free plan first, then the all-models free plan.
- So two pairs of different models can be on different free plans. Name the glasses in `x-device-id` to see the right one.

### 11.9 Testing device-based plans
- You don't need real glasses. Register a test MAC address on the portal's **Devices** page and bind it with `POST /v2/devices/bind { macAddress }`. Its `id` goes in `x-device-id`. The store test app's **Use test device** switch does exactly this.
- Give the test device a model in the portal, so model plans apply.
- Test: no glasses; a pair with no model; one model; two pairs of the same model (one quota); two models (two plans); switching pairs; unbinding a pair with a model plan.

---

## 12. Testing

- **Use the store test app** (`thinkar-mono/store-test-app`) as a working reference: it signs in with an app key, binds a test device for `x-device-id`, loads plans, checks, buys, saves, finishes, restores and logs every call.
- Test against our dev or QA server with **sandbox** purchases (Apple sandbox testers; Google license testers).
- Cases to cover:
  1. Sign in **with** your key, then confirm `GET /v2/me/plans` shows your plans, not AiLENS's.
  2. Sign in with a wrong key → `400 APP_KEY_INVALID`.
  3. Buy, then kill the app before finishing → on relaunch the purchase is sent again and finished.
  4. Buy a second plan for the same glasses → `check` refuses with `STORE_PLAN_OVERLAP`.
  5. A model-only plan with other glasses or no glasses → `STORE_PLAN_NOT_FOR_DEVICE`.
  6. Google plan change uses the replace flow; only one subscription remains in Play.
  7. Restore on a fresh install signs the plan back in; restore while signed in to another account → `other_account`.
  8. Use up a quota → the next metered request is refused with the right code, and the live call ends with `subscription_refused` / `4402`.
  9. An AI photo over the limit → `service_refused`, and the call goes on.
  10. `GET /v2/me/subscription` with and without `x-device-id`.
- Sandbox renewals are fast (minutes). Expect `expiresAt` and `monthStart` to move quickly.

---

## 13. Complete Checklist

**Set-up**
- [ ] Store and portal set-up done by your admin (the admin guide's end-to-end test passes).
- [ ] App key received from **Subscriptions → Apps** and configured (AiLENS: `ailens`).
- [ ] A build with the store library uploaded to Play Console.
- [ ] Separate test app (bundle ID / package) pointed at our test server.

**Sign-in and headers**
- [ ] `x-app-key` on every call that creates a session, in every app (AiLENS: `ailens`). The key is registered in each environment's portal.
- [ ] `APP_KEY_INVALID` handled as a set-up error.
- [ ] Partner app: no `x-install-id`. AiLENS: keeps it.
- [ ] `x-device-id` on every REST call once glasses are paired; `device_mac` on live sessions.

**Plans and purchases**
- [ ] Plans from `GET /v2/me/plans`; prices from the store; `blocked` and `replaces` explained.
- [ ] `POST /v2/me/subscription/check` before **every** payment sheet.
- [ ] `accountToken` in every purchase (`appAccountToken` / `obfuscatedAccountId`).
- [ ] Purchase sent to `/apple` or `/google`; finished **only** after `200`.
- [ ] Unfinished purchases re-sent on launch and after sign-in; each purchase sent once.
- [ ] `cancelNeeded` shown with a link to the store's settings.
- [ ] Google plan change uses the replace flow.
- [ ] Restore button; `restored[]` results shown; rate limit respected.

**Device-based plans** (if any plan is for some models only)
- [ ] Plan state kept per pair of glasses; switching pairs updates `x-device-id` and reloads the plan and plans list (§11.4).
- [ ] Each owned pair shows the plan that covers it, matched by `modelId` (§11.5).
- [ ] Model plans are bought from the screen of those glasses, with their `x-device-id` (§11.6).
- [ ] A held plan with no glasses of its models is explained, with a Manage subscription link (§11.7).
- [ ] Tested with no glasses, a pair with no model, two pairs of one model, and two models (§11.9).

**Usage and refusals**
- [ ] `GET /v2/me/subscription` on open, foreground, after purchase/restore/refusal, glasses change.
- [ ] Amounts parsed as big integers; time shown in minutes.
- [ ] No client-side gating of features.
- [ ] HTTP `SUBSCRIPTION_*` codes handled on photo translation and teleprompter.
- [ ] Socket.IO `subscription_refused` (no reconnect) and `service_refused` handled.
- [ ] WebSocket close `4402` handled (no reconnect).
- [ ] Plan cache cleared on sign-out.

---

## 14. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| The app shows AiLENS's plans | No `x-app-key` on sign-in (the fallback counts it as AiLENS) | Send it on every sign-in call; sign in again |
| Sign-in refused with no key sent | The no-key fallback has been removed | Send `x-app-key` |
| Sign-in fails with `400 APP_KEY_INVALID` | Wrong key, or the app isn't registered in this environment's portal | Check the key; register the app in **Subscriptions → Apps** there |
| The user is signed out of AiLENS when they sign in to a partner app | The partner app sends `x-install-id` | Remove it from the partner app |
| A model-only plan is missing, or `STORE_PLAN_NOT_FOR_DEVICE` | No `x-device-id`, an id the user doesn't own, or other glasses | Send the owned device's id from `GET /v2/devices` |
| `deviceId: null` in `GET /v2/me/subscription` | Same as above | Same as above |
| A model plan doesn't apply on glasses of its model | The glasses have no model (`modelId: null`), or the user doesn't own them | Ask staff to set the device's model; check `GET /v2/devices` |
| The wrong plan shows after switching glasses | Plan state reused from the other pair | Reload per pair (§11.4) |
| `STORE_PLAN_OVERLAP` when moving from a G09 plan to an all-models plan | Different models can't swap in place | Cancel the old plan; buy the new one once it ends (§10.2) |
| The user still pays for a plan after selling their glasses | Unbinding doesn't end a subscription | Show it (§11.7); the user cancels in the store |
| Two pairs of one model use up the quota twice as fast | They share one model-plan quota | Expected (§11.3) |
| `STORE_PRODUCT_UNKNOWN` | Product ID not attached to a plan, wrong app key, or the plan isn't published | Check with us |
| `STORE_PURCHASE_INVALID` on QA / staging | A production purchase sent to a test server, or a purchase from another app | Use sandbox purchases on test servers, and the right build |
| `STORE_SANDBOX_CONFLICT` | Testing with an account that holds a real plan | Test with an account that has no real plan |
| The same purchase comes back on every launch | It was never finished (our answer wasn't `200`) | Look at the error code; fix it, and it's finished on the next send |
| Google refunds the purchase after 3 days | It never reached us, so we never acknowledged it | Send it to `/google`; re-send unacknowledged purchases on launch |
| The user is charged for two Google plans | A plan change didn't use the replace flow | Use the replace flow with the old purchase token |
| The reviewer loses access mid-review | The live app's sandbox notification URL points at a test server | Point both URLs at our live server |
| A live call keeps reconnecting after its limit | The app treats `subscription_refused` / `4402` as a drop | Stop reconnecting on them |
| Usage looks a minute behind | Live time is saved every 30 s | Expected |
| `429 RATE_LIMITED` on restore | More than 10 restores in 15 minutes | Restore on a button press only; honor `retry-after` |

---

## 15. Common Mistakes
- Deciding access on the phone instead of letting the server answer.
- Opening the payment sheet without `POST /v2/me/subscription/check`.
- Buying without the account token, or with a token from another user or app.
- Finishing (or acknowledging) the transaction before our `200`.
- Finishing it after a `503 STORE_UNAVAILABLE`.
- Not re-sending unfinished purchases on launch.
- Sending the same purchase twice at once (listener + launch replay).
- Showing a hard-coded price instead of the store's.
- Treating amounts as JS numbers, or `quota: null` as zero (it means unlimited).
- Any app forgetting `x-app-key` (AiLENS included), or an app other than AiLENS sending `x-install-id`.
- Not sending `x-device-id`, so model-only plans never show.
- Treating a plan as tied to one pair of glasses instead of a glasses model.
- Reusing one pair's plan state for another pair after a switch.
- Adding up usage on the phone instead of reading `used` and `left`.
- A Google plan change without the replace flow.
- Auto-reconnecting after `subscription_refused` or close `4402`.
- Taking a photo yourself after `service_refused`.
- Keeping the previous user's plan after sign-out.
- Porting the V1 `subscription` object. It is deprecated.

---

## 16. Reference

### 16.1 Endpoints
| Method | Path | Body | Answer |
|---|---|---|---|
| GET | `/v2/me/plans` | — | `{ plans: PlanOffer[] }` |
| GET | `/v2/me/subscription` | — | `MySubscription` |
| POST | `/v2/me/subscription/account-token` | — | `{ accountToken }` |
| POST | `/v2/me/subscription/check` | `{ store, productId, basePlanId? }` | `{ accountToken, replaces }` |
| POST | `/v2/me/subscription/apple` | `{ signedTransaction }` | `MySubscription` |
| POST | `/v2/me/subscription/google` | `{ productId, purchaseToken }` | `MySubscription` |
| POST | `/v2/me/subscription/restore` | `{ apple: string[], google: { productId, purchaseToken }[] }` (≤ 20 each) | `MySubscription & { restored }` |
| POST | `/v2/webhooks/app-store` | (Apple → us) | Not for apps |
| POST | `/v2/webhooks/google-play` | (Google → us) | Not for apps |

All `/v2/me/*` calls need the session (`Authorization: Bearer`) and take `x-device-id`. Full schemas: `GET /openapi.json` on each environment.

### 16.2 Headers
| Header | Where | Purpose |
|---|---|---|
| `x-app-key` | Every call that creates a session, **every app** | The app whose plans apply. AiLENS: `ailens`. Required: the no-key fallback is being removed |
| `x-device-id` | Every REST call once paired | The glasses in use (device UUID) |
| `device_mac` (query) | Live agent / translation handshake | The glasses in use |
| `x-install-id` | Sign-in, **AiLENS only** | One phone per account |

### 16.3 Error codes
| Code | HTTP | Where | What the app does |
|---|---|---|---|
| `APP_KEY_INVALID` | 400 | Sign-in | Set-up error: fix the key |
| `SUBSCRIPTION_REQUIRED` | 403 | Metered requests | Offer plans |
| `SUBSCRIPTION_EXPIRED` | 403 | Metered requests | Offer renewal |
| `SUBSCRIPTION_NOT_FOR_DEVICE` | 403 | Metered requests | Ask for the right glasses |
| `SUBSCRIPTION_QUOTA_REACHED` | 403 | Metered requests | Show when it resets, or offer plans |
| `STORE_PLAN_OVERLAP` | 409 | `check` | Don't open the sheet; point to the current plan |
| `STORE_SANDBOX_CONFLICT` | 409 | `check` | Test with another account |
| `STORE_PLAN_NOT_FOR_DEVICE` | 403 | `check`, purchase | Ask for the right glasses |
| `STORE_PRODUCT_UNKNOWN` | 422 | `check`, purchase, account token | Set-up error |
| `STORE_PURCHASE_INVALID` | 422 | Purchase | Don't finish; generic error |
| `STORE_PURCHASE_OTHER_ACCOUNT` | 409 | Purchase | "Sign in with the account that bought it"; don't finish |
| `STORE_UNAVAILABLE` | 503 | Purchase, restore | Don't finish; retry later |
| `RATE_LIMITED` | 429 | Restore | Honor `retry-after` |

### 16.4 Real-time signals
| Channel | Session refused or ended | One use refused, call goes on |
|---|---|---|
| Socket.IO `/live-agent` | `subscription_refused` `{ reason, message }`, then disconnect | `service_refused` `{ service, reason }` |
| `/v2/assistant/live` | Close `4402`, text = reason | `{ type: "service_refused", service, reason }` |
| `/v2/translation/live` | Close `4402`, text = reason | — |
