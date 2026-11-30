# V2 Subscription Admin Guide

How to set up subscriptions from start to finish: the app and its products in the App Store and Google Play, the keys that let our server talk to both stores, the store notifications, and the app and its plans in the ThinkAR portal. Once this is done, the app developers follow the V2 Subscription Integration Guide.

---

## 1. Introduction

### 1.1 Who does what
Two people (or teams) share this work:

| Role | Who | Works in |
|---|---|---|
| **Store admin** | The app owner: the partner for a partner app, ThinkAR for AiLENS | App Store Connect, Google Play Console |
| **ThinkAR super-admin** | ThinkAR staff | The ThinkAR portal (Subscriptions), and our Google Cloud project |

Each section below starts with who does it.

### 1.2 The whole set-up at a glance
| # | Step | Who | Section |
|---|---|---|---|
| 1 | Decide the apps per environment | Both | §2 |
| 2 | App Store: agreement, IDs, subscription groups, products | Store admin | §3.1–§3.4 |
| 3 | App Store: In-App Purchase key (.p8), Key ID, Issuer ID | Store admin | §3.5 |
| 4 | App Store: Server Notifications URLs | Store admin | §3.6 |
| 5 | Google Cloud: service account, JSON key, Pub/Sub (once per environment) | ThinkAR super-admin | §4 |
| 6 | Google Play: build, subscriptions and base plans | Store admin | §5.1–§5.3 |
| 7 | Google Play: invite our service account, notifications topic | Store admin | §5.4–§5.5 |
| 8 | Portal: register the app, upload the keys, check the connection | ThinkAR super-admin | §6.1–§6.5 |
| 9 | Portal: create and publish the plans, hand over the app key | ThinkAR super-admin | §6.6–§6.8 |
| 10 | Test a purchase end to end | Both | §7 |

### 1.3 Every value you will need
| Value | Example | Comes from | Who gets it | Goes into |
|---|---|---|---|---|
| App key | `partner_app` | Chosen when the app is registered in the portal | App developers | The app's sign-in (`x-app-key`) |
| iOS bundle ID | `com.partner.app` | App Store Connect / Xcode | ThinkAR | Portal: **iOS bundle ID** |
| Apple ID (the app's number) | `6642646426` | App Store Connect → App Information | ThinkAR | Portal: **Apple app ID** |
| Issuer ID | `57246542-96fe-1a63-e053-0824d011072a` | App Store Connect → Integrations | ThinkAR | Portal: **Issuer ID** |
| Key ID | `2X9R4HXF34` | App Store Connect → Integrations | ThinkAR | Portal: **Key ID** |
| In-App Purchase key | `SubscriptionKey_2X9R4HXF34.p8` | App Store Connect → Integrations (download once) | ThinkAR, by a secure channel | Portal: **Upload Apple key** |
| Subscription group | `Ultra glasses` | App Store Connect | — | Stays in App Store Connect. One per set of glasses models (§3.3); the server's `apple.group` key says which plans share one |
| Apple product ID | `com.partner.ultra.monthly` | App Store Connect | ThinkAR | Portal plan: **Apple product ID** |
| Android package | `com.partner.app` | Play Console / the app's `applicationId` | ThinkAR | Portal: **Android package** |
| Google product ID | `ultra` | Play Console | ThinkAR | Portal plan: **Google product ID** |
| Google base plan ID | `monthly` | Play Console | ThinkAR | Portal plan: **Google base plan** |
| Service account JSON key | `thinkar-play-….json` | ThinkAR's Google Cloud project | Nobody: it stays with ThinkAR | Portal: **Upload Google key** |
| Service account email | `play-api@thinkar-….iam.gserviceaccount.com` | Portal (Apps page, after the upload) | Store admin | Play Console: **Invite new users** |
| Pub/Sub topic name | `projects/thinkar-prod/topics/play-notifications` | ThinkAR's Google Cloud project | Store admin | Play Console: **Monetization setup** |
| API host | `https://api.example.com` | ThinkAR, per environment | Store admin | App Store Server Notifications URLs |

---

## 2. Plan the Apps per Environment
**Who:** both.

Our server runs in several environments (dev, QA, staging, production). Each store app talks to exactly one of them.

| Environment | Store app | Purchases the server accepts |
|---|---|---|
| Production | Your live app (live bundle ID and package) | App Store / Play **production and sandbox**: Apple's reviewers buy with sandbox accounts in the live app |
| Dev, QA, staging | A **separate test app** with its own bundle ID and package (e.g. `com.partner.app.qa`) | **Sandbox only** |

- Register **one portal app per environment**, in that environment's portal, with that environment's bundle ID and package. Use the **same app key** in every environment so the developers set one value.
- A bundle ID or package can belong to only one app in an environment. The portal refuses a second one ("Another app already uses this bundle ID").
- AiLENS already exists in every environment (app key `ailens`), without a bundle ID or package. Fill them in per environment (§6.1).
- **Never point the live app's sandbox notifications at a test server.** The reviewers' renewals would go there, and the reviewer would lose access mid-review.

---

## 3. Apple: App Store Connect
**Who:** the store admin. Roles: **Account Holder** or **Admin** for the key (§3.5); **Account Holder**, **Admin** or **App Manager** for the other steps.

### 3.1 Sign the Paid Apps Agreement
- **Business** (Agreements, Tax, and Banking) → the **Paid Apps** agreement. The Account Holder signs it, and adds tax and banking details.
- Apple requires it to be active for In-App Purchases. Do it first: everything below waits on it.

### 3.2 Find the bundle ID and the Apple ID
1. **Apps** → select the app → sidebar **General** → **App Information**.
2. Under **General Information**, note:
   - **Bundle ID**: the same as in Xcode, e.g. `com.partner.app`. It can't be changed after a build is uploaded.
   - **Apple ID**: the app's number, e.g. `6642646426`. It's also in the App Store link (`…/id6642646426`). This is **not** the bundle ID, and not your personal Apple account.

The app record must exist first: **Apps** → **+** → **New App**, with the bundle ID registered in your developer account.

### 3.3 Create the subscription groups
Plans in one group replace each other: that's how a user upgrades or downgrades. Our server treats plans with **exactly the same glasses models** as one store subscription, so you need **one group per set of models**:

| Group | Holds | `apple.group` the server reports |
|---|---|---|
| One for plans that work on any glasses (e.g. `All glasses`) | The all-models plans | `all-models` |
| One per glasses model you sell model-only plans for (e.g. `Ultra glasses`) | That model's plans | That model's id |
| One per **combination** of models, if a plan covers several (e.g. `G09 + Ultra`) | Plans with exactly those models | The model ids, sorted, joined with commas |

- `apple.group` (in `GET /v2/me/plans`) is a key, not the group's name in App Store Connect. **Every plan with the same key must be in the same App Store group**, and plans with different keys in different groups. Check it after you publish the plans (§6.6).
- A user can hold one plan per glasses model, so a G09 plan and an Ultra plan (two groups) can both be held. An all-models plan can't be held beside any other.
- Name the groups after the glasses (users see the localized name in their subscription settings).

**Steps:** **Apps** → select the app → sidebar **Monetization** → **Subscriptions** → **+** next to Subscription Groups → enter a **Reference Name** → **Create**. Under the group, add a **Localization** (display name shown to users).

### 3.4 Create the subscriptions
Create one subscription for each paid plan you'll sell.

1. **Monetization** → **Subscriptions** → select the group → **Create** (or **+**).
2. Enter a **Reference Name** and a **Product ID** (e.g. `com.partner.ultra.monthly`) → **Create**. The product ID is permanent and can never be used again, even after deletion.
3. **Subscription Duration:** 1 week, 1 month, 2 months, 3 months, 6 months or 1 year → **Save**.
4. **Subscription Prices:** choose the currency and price → **Next** → confirm the other countries' prices.
5. **Availability:** the countries and regions.
6. **App Store Localization:** a display name and description.
7. **Review Information:** a screenshot of the purchase screen and review notes.
8. **Family Sharing: leave it off.** Our server doesn't serve family-shared purchases. **Once you turn Family Sharing on, Apple won't let you turn it off.**
9. **Save**.

- The first subscription, and the first group, must be submitted for review **with a new app version**.
- New products and changes can take up to an hour to appear in sandbox.
- Note each **product ID** and its **group** for ThinkAR (§3.7).

### 3.5 Generate the In-App Purchase key (.p8)
Our server signs every App Store Server API call with this key. **Role: Account Holder or Admin.**

1. **Users and Access** → the **Integrations** tab → in the sidebar, under **Keys**, **In-App Purchase**.
2. **Generate In-App Purchase Key** (or **+** if a key already exists) → enter a name (e.g. `ThinkAR server`) → **Generate**.
3. **Download Key** → **Download**. You get a `.p8` file. **It can be downloaded only once.** Keep it in a password manager.
4. Note the two IDs on the same page:
   - **Issuer ID**: your developer team's ID (a UUID). Every key in the team shares it.
   - **Key ID**: this key's ID (10 characters), shown with the key.

- Use an **In-App Purchase** key. The portal upload expects this key type.
- **One key per Apple team is enough.** Apps in the same team (same Issuer ID) share it in the portal: upload it once, for one of them.
- Send the `.p8` to the ThinkAR super-admin by a secure channel (a password-manager share), **never** by email or chat. Send the Issuer ID and Key ID with it.
- **If the key leaks,** revoke it on the same page, generate a new one and send it to ThinkAR. Revoking stops our server's Apple calls until the new key is uploaded.

### 3.6 Set the App Store Server Notifications URLs
Apple tells our server about renewals, failed payments, cancellations and refunds through these URLs.

1. **Apps** → select the app → **General** → **App Information**.
2. Scroll to **App Store Server Notifications**.
3. Under **Production Server URL**, **Set Up URL** (or **Edit**) → enter `https://<API host>/v2/webhooks/app-store` → choose **Version 2** → **Save**.
4. Under **Sandbox Server URL**, do the same.

| Store app | Production Server URL | Sandbox Server URL |
|---|---|---|
| Live app | `https://<production API host>/v2/webhooks/app-store` | **The same production URL** (Apple's reviewers) |
| Test app (QA, staging, dev) | That environment's URL | That environment's URL |

- **Set both URLs.** If only a sandbox URL is set, Apple sends no production notifications. If only a production URL is set, Apple sends both kinds there.
- Choose **Version 2**. Version 1 is deprecated, and our server reads only Version 2.
- The ThinkAR super-admin can test the URL from the portal (§6.5).

### 3.7 Sandbox testers
**Users and Access** → **Sandbox** → **+** (the first time, **Create Test Accounts**) → name, an email that isn't an Apple account yet, a password, the App Store country → **Create**.

On the iPhone, the tester signs in under **Settings → Developer → Sandbox Apple Account** (Developer Mode on). They don't sign out of their own Apple account.

### 3.8 Send to ThinkAR
| Value | From |
|---|---|
| Bundle ID and Apple ID, per environment | §3.2 |
| Issuer ID, Key ID and the `.p8` (secure channel) | §3.5 |
| Each subscription's product ID, group and duration | §3.3–§3.4 |
| Which plan each product is for | Your plan list |

---

## 4. Google Cloud: Our Play Service Account (Once per Environment)
**Who:** the ThinkAR super-admin, with owner access to ThinkAR's Google Cloud project for that environment.

Unlike Apple, **one Google key serves every app in an environment**. The partner never creates a Google key: they invite our service account into their Play Console (§5.4).

### 4.1 Enable the Play API
1. Pick (or create) the environment's Google Cloud project.
2. Open **APIs & Services** → **Library** → **Google Play Android Developer API** → **Enable**.

Linking the Cloud project in Play Console is no longer needed.

### 4.2 Create the service account and its JSON key
1. **IAM & Admin** → **Service accounts** → **Create service account** → a name (e.g. `play-api`) → **Create and continue** → no project roles needed → **Done**.
2. Select the service account → **Keys** tab → **Add key** → **Create new key** → **JSON** → **Create**. The file downloads once.
3. Keep the file in the password manager. You'll upload it in §6.3.

- If key creation is blocked, the organization enforces `iam.disableServiceAccountKeyCreation` (the default for organizations created since May 2024). An organization admin must allow it for this project.
- At most 10 keys per service account. Keys don't expire. Delete old keys once a new one is uploaded.

### 4.3 Pub/Sub for Play's notifications
1. **Pub/Sub** → **Topics** → **Create topic** (e.g. `play-notifications`). Its full name is `projects/<project id>/topics/<topic>`.
2. On the topic → **Permissions** → **Add principal** → `google-play-developer-notifications@system.gserviceaccount.com` → role **Pub/Sub Publisher** → **Save**.
3. Create a **push subscription** on the topic:
   - Endpoint: `https://<API host>/v2/webhooks/google-play`.
   - **Enable authentication**, with a service account that signs the push, and an audience of your choice.
4. Put the three values in the environment's Terraform variables: `google_play_push_audience`, `google_play_push_service_account`, `google_play_push_subscription`, then apply. Until they're set, the webhook answers `503` and Play's notifications are lost.

One topic serves every app in the environment.

### 4.4 Send to each store admin
- The **service account's email** (`client_email` in the JSON, also shown in the portal after §6.3).
- The **topic name** `projects/<project id>/topics/<topic>`.

---

## 5. Google Play Console
**Who:** the store admin. Role: Play Console owner or admin (to invite users and manage products).

### 5.1 Find the package name
The package name is the app's `applicationId`, e.g. `com.partner.app`. Play Console shows it under the app's name in **All apps** and at the top of the app's dashboard. It can never change.

### 5.2 Upload a build with Play Billing
Play enables subscriptions only after a build that includes the **Google Play Billing Library** is uploaded. Any track works, including **Internal testing**. Ask the developers for one first.

### 5.3 Create the subscriptions and base plans
In Google Play, a **subscription** (product) holds one or more **base plans** (billing periods). Each ThinkAR paid plan points at one product + one base plan.

1. **Monetize with Play** → **Products** → **Subscriptions** → **Create subscription**.
2. **Product ID** (e.g. `ultra`: lowercase letters, numbers, `_` and `.`; up to 40 characters; permanent and never reusable) and **Name** → **Create**.
3. In the subscription, **Add base plan**:
   - **Base plan ID** (e.g. `monthly`: lowercase letters, numbers and `-`; can't change after activation).
   - Type **Auto-renewing**.
   - **Billing period** (weekly to yearly).
   - **Grace period** and **Account hold**: keep them on. Our server keeps access during grace and stops it on hold.
   - **Manage country/region availability** → **Apply**; set the prices.
4. **Save** → **Activate**. A subscription can't be sold until at least one base plan is active.
5. Note each **product ID** and **base plan ID** for ThinkAR.

### 5.4 Invite our service account
1. **Users and permissions** → **Invite new users**.
2. Email: **the service account email from ThinkAR** (§4.4).
3. **Account permissions**, tick:
   - **View financial data, orders, and cancellation survey responses**
   - **Manage orders and subscriptions**
4. **Invite user**.

- The first permission is account-wide only, so use account permissions, not app permissions.
- New permissions can take a while to reach the API. Until they do, the portal's connection check shows **not invited** (§6.4). Check again later.

### 5.5 Real-time developer notifications
1. Open the app → **Monetize with Play** → **Monetization setup**.
2. Under **Real-time developer notifications**, tick **Enable real-time notifications**.
3. **Topic name:** the name from ThinkAR, `projects/<project id>/topics/<topic>`.
4. Notification content: subscriptions (and voided purchases, if offered).
5. **Save changes** → **Send Test Message**. The test reaches our server; it isn't a purchase.

Set this up for each app (live and test apps), with the topic of the environment that app talks to.

### 5.6 License testers
In the developer account's settings (not an app's): **License testing** → add the testers' Google account emails, or a Google Group → **Save changes**. Testers buy with test cards and are never charged.

Test renewals are fast: a monthly plan renews every 5 minutes, a yearly one every 30 minutes, up to six times. A test purchase that isn't acknowledged is refunded after 3 minutes, so our server must save it quickly.

### 5.7 Send to ThinkAR
| Value | From |
|---|---|
| Package name, per environment | §5.1 |
| Each product ID and base plan ID, and which plan it is for | §5.3 |
| "Service account invited" and "notifications set" | §5.4–§5.5 |

---

## 6. The ThinkAR Portal
**Who:** the ThinkAR super-admin. Admins can view these pages; only super-admins can change them.

Everything here is under **Subscriptions** in the portal, separately in each environment.

### 6.1 Register the app
**Subscriptions** → **Apps** → **Register app**.

| Field | What to enter |
|---|---|
| **Name** | The app's name, e.g. `Partner App` |
| **Key** | The app key. Filled in from the name; change it if you like. **Fixed once saved:** the apps send it. Use the same key in every environment |
| **iOS bundle ID** | From §3.2. Empty: not sold on the App Store |
| **Android package** | From §5.1. Empty: not sold on Google Play |
| **Apple app ID** | The Apple ID number from §3.2, **not** the bundle ID |
| **Key ID** | From §3.5 |
| **Issuer ID** | From §3.5 |
| **Active** | On. Off: the app's plans can't be bought or used |
| **Enforce limits** | Off for now (§6.8) |

- Fill in **all three Apple fields, or none**, and only with an iOS bundle ID.
- **In production, an Apple plan can't be published until the three Apple fields are filled in.** In other environments a plan can be tried before Apple is set up.
- Registering an app or adding a plan needs no reason. **Every change to an existing app or plan asks for one**, which goes in the audit log.
- For **AiLENS**, don't register a new app: open **AiLENS** → edit → fill in the bundle ID, package and Apple fields for this environment. Its key is `ailens`.

**Every app that signs users in needs an app**, including apps that sell nothing, such as the **OTA tool** or another internal tool. Sign-ins without a key still count as AiLENS for now, but that fallback is being removed: after that, an app without a key can't sign in.
1. **Subscriptions** → **Apps** → **Register app**. For an app that sells nothing, fill in only **Name** and **Key**: leave the store and Apple fields empty, and publish no plans. An app with no published plan isn't limited at all.
2. Copy the **Key** and give it to the app's developers, or to the coding agent doing the work. They add it to the app as `x-app-key`.
3. Register the app, with the same key, in **every** environment (dev, QA, staging, production) **before** a build that sends the key ships there. A key that isn't registered in an environment refuses every sign-in with `APP_KEY_INVALID`.

### 6.2 Upload the Apple key
Open the app → **Store connection** → **Upload Apple key** → choose the `.p8` from §3.5.

- The upload needs the Apple app ID, Issuer ID and Key ID first ("Fill in the Apple ID, issuer ID and key ID in Edit app first").
- The key is saved for that Issuer ID + Key ID, so every app with the same IDs uses it.
- The portal checks the file. "That file isn't an App Store Connect key (.p8)" means the wrong file.
- Keys go into the environment's store key vault and are **never shown again**. To change one, upload the new key.

### 6.3 Upload the Google key (once per environment)
**Subscriptions** → **Apps** → the Google key card → **Upload Google key** (or **Replace Google key**) → choose the JSON from §4.2.

- One key for the whole environment: replacing it changes it for **every** app.
- After the upload, the card shows the **service account email**. That's the address the store admins invite (§5.4).

### 6.4 Check the store connection
Open the app → **Store connection** → **Check again**. Both stores should say **Connected**.

| State | Meaning | Fix |
|---|---|---|
| Connected | The store answered with our key | — |
| Not sold | No bundle ID (Apple) or package (Google) on the app | Fill it in if the app sells there |
| Set-up incomplete | Apple only: the Apple app ID, Issuer ID or Key ID is empty | Edit the app (§6.1) |
| No key vault | This environment has no store key vault yet | Infrastructure task (`store-key-vault.tf`) |
| Key missing | No key uploaded for this app's Issuer ID + Key ID, or no Google key | §6.2 / §6.3 |
| Key rejected | The store refused the key: revoked, or from the wrong Apple team or Google project | A new key from the store admin; check the Issuer ID and Key ID |
| App not found | The store doesn't know this bundle ID or package for that key | Check the bundle ID / package, and that the key's team owns the app |
| Notification URL missing | Apple only: no notification URL for this environment, or Apple hasn't started using a new one yet | §3.6, then check again in a few minutes |
| Not invited | Google only: our service account isn't in this app's Play Console with the right permissions | §5.4; permissions can take a while to apply |
| Unavailable | The store didn't answer | Check again |

The check calls the store environment this server takes first: production on the production server, sandbox elsewhere.

### 6.5 Send an App Store test notification
Open the app → **Store connection** → **Send test notification**. Apple sends it to the URL from §3.6, and it shows on **Subscriptions** → **Store notifications** within a minute. If it doesn't, the URL in App Store Connect is wrong or not Version 2.

### 6.6 Create the plans
Open the app → **New plan**. The wizard has five steps:

| Step | Fields |
|---|---|
| **Basics** | **Name** (what staff see), **Code** (filled in from the name; fixed once saved; the apps see it), **Description**, **Device models** (tick models for a model-only plan; leave all unticked for every model) |
| **Type** | **Free** (what users get without another plan), **Paid** (sold in the App Store and Google Play), or **Staff** (not sold; staff give it to users by email). Paid: **Billing** period, **Reference price** and **Currency**, needed to publish |
| **Services** | Add each service the plan includes, with an **Amount** or **Unlimited**. A service not added is not in the plan |
| **Store** | Paid plans: **Apple product ID**, **Google product ID** and **Google base plan**, from §3.4 and §5.3. A paid plan needs at least one store product to be published |
| **Review** | Check everything, then **Save draft** or **Publish** |

- **Free plans:** one for every model, plus at most one per model. A user with no other plan gets the free plan for their glasses' model, or else the all-models one.
- **One paid plan per subscription product:** the Apple product, and the Google product + base plan, belong to one plan.
- **Groups and models must match:** put a model-only plan's Apple product in that model's group (§3.3), and an all-models plan's product in the all-models group. After publishing, `GET /v2/me/plans` shows each plan's `apple.group` key: plans with the same key must share an App Store group.
- **A plan is for glasses models, never for one pair.** A model plan covers every pair of those models the user owns, and they share its quota. Unbinding glasses doesn't end a plan.
- **Which plan changes users can make:** a paid plan can only be swapped for one with exactly the same models, in the same store (an Apple group upgrade, or Google's replace flow). Moving between a model plan and an all-models plan, or to the other store, is refused until the old plan ends. Keep that in mind when you split plans by model: a user can't upgrade from "G09 Basic" to an all-models "Pro" in one step.
- **Model plans need devices with a model.** Glasses whose device record has no model get only all-models plans. Check the device models on the **Devices** page.
- **Reference price** is for staff only. The apps always show the store's own price.
- The plan's **services and amounts** are what the server meters. See the services list in the integration guide §2.3.
- **Once an app has a published plan, its limits are worked out.** An app with no published plan isn't limited at all.

To stop selling a plan, **Archive plan**: people on it keep it until it ends, and it can't be published again. **Delete plan** works only while no one is on it.

### 6.7 Hand over to the developers
Give the app's developers:
- The **app key** (the same in every environment).
- The **API host** for each environment.
- Each plan's **code**, and which store products it uses.
- The link to the V2 Subscription Integration Guide.

AiLENS's key is `ailens`; its developers already have it.

### 6.8 Turn on the limits
Open the app → edit → **Enforce limits**. Off, the numbers are worked out and shown, but nothing is refused. Turn it on when the plans are tested.

You can change this switch only in **dev** and **QA**. In staging and production it is locked until the store stage is released ("Locked in production until the store stage").

---

## 7. Test It End to End
**Who:** both.

1. **Portal:** **Store connection** says **Connected** for both stores (§6.4), and the App Store test notification arrives (§6.5).
2. **Play Console:** **Send Test Message** (§5.5). The message reaches our server.
3. **Buy in sandbox:** with a test app on a test server, a sandbox tester (Apple) or license tester (Google) buys a plan.
4. **Portal:** **Subscriptions** → **Subscribers** → find the tester: the plan shows as active, with the store and expiry.
5. **Renewal:** wait for a sandbox renewal (minutes). A new notification shows on **Store notifications**, and the expiry moves.
6. **Cancel** in the store's subscription settings. The plan stays until its expiry, then ends.
7. **Daily check:** **Subscriptions** → **Daily check**. The latest run has no errors.

Repeat steps 3–6 on the live app with a sandbox account before release. That's the path Apple's reviewers take.

---

## 8. Running It

| Task | Where | Who |
|---|---|---|
| See a user's plans and store history | **Subscriptions** → **Subscribers** → the user | Admin |
| Re-read a plan from its store | Subscriber → the plan → re-read | Super-admin |
| Move a store purchase to another account (the user bought on the wrong account) | Subscriber → the plan → move | Super-admin |
| See store notifications, and retry a failed one | **Subscriptions** → **Store notifications** | Admin views; super-admin retries |
| The daily store check, and running it now | **Subscriptions** → **Daily check** | Admin views; super-admin runs |
| Give a plan by hand | A **Staff** plan → add users by email | Super-admin |
| Replace a leaked Apple key | Store admin revokes and makes a new one (§3.5); super-admin uploads it (§6.2) | Both |
| Replace the Google key | New key in Google Cloud (§4.2); **Replace Google key** (§6.3); delete the old key in Cloud | Super-admin |
| A new product or price | Store admin creates it in the store; super-admin adds it to a plan, or a new plan | Both |

---

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| The `.p8` upload is refused | Wrong file (e.g. an APNs key), or the Apple fields are empty | Use the In-App Purchase key; fill in the Apple fields first |
| Key rejected (Apple) | Key revoked, or Issuer ID / Key ID from another team | Check the IDs against App Store Connect; upload a fresh key |
| App not found (Apple) | Wrong bundle ID, or the key's team doesn't own the app | Fix the bundle ID; use a key from the team that owns the app |
| Apple notifications never arrive | URL not set, wrong host, Version 1, or only a sandbox URL | §3.6; send a test from the portal (§6.5) |
| The reviewer loses access mid-review | The live app's sandbox URL points at a test server | Point both URLs at production |
| Not invited (Google) | Service account not invited, wrong permissions, or not applied yet | §5.4; check again later |
| Play notifications never arrive | Topic not set in Play Console, publisher role missing, or the push subscription / Terraform values not set | §4.3, §5.5 |
| The JSON upload is refused | Not a service account key (e.g. an OAuth client file) | Create the key under the service account (§4.2) |
| Google test purchases are refunded after 3 minutes | Our server never saved them, so never acknowledged them | Check the app sends purchases to our server; check the Google connection |
| The apps get `STORE_PRODUCT_UNKNOWN` | The product isn't on a published plan of that app | Add it on the plan's **Store** step; publish |
| The apps get `APP_KEY_INVALID` | The app key the developers use doesn't exist in that environment | Check the app's **Key** in that environment's portal |
| A partner app shows AiLENS's plans | The app doesn't send its app key | Developers: integration guide §4.1 |
| Products don't load in the app | Paid Apps Agreement not active (Apple), no active base plan or no billing build (Google), or created less than an hour ago | §3.1, §5.2, §5.3 |
| A family-shared purchase doesn't restore | Family Sharing was turned on | Expected: it can't be turned off; our server ignores shared purchases |

---

## 10. Keeping the Keys Safe
- The `.p8` and the JSON key are **private keys**. Anyone who has one can call the store's API as you.
- Both can be downloaded **once**. Keep them in a password manager, shared only with the people who upload them.
- Never send them by email or chat, and never commit them to a repository.
- In the portal, keys are write-only: they go into the environment's store key vault and are never shown again.
- If a key leaks, revoke it in the store or Google Cloud, make a new one, and upload it straight away.
