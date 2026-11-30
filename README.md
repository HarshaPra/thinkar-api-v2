# ThinkAR API V2 Skill

Rules and reference material for AI coding agents that work on a client app (iOS, Android, React Native/Expo, web or API client) against ThinkAR API V2. It covers two tasks:

| Task | What the agent does |
|---|---|
| **A. Migrate V1 → V2** | Moves an app off `/api/v1` (JWT + refresh, terminals, separate translation host) onto `/v2` (session token, devices, one host) |
| **B. Add V2 subscriptions** | Adds plans and in-app purchases to AiLENS or a partner app: `x-app-key` sign-in, `x-device-id`, `/v2/me/plans`, `/v2/me/subscription`, App Store and Google Play purchases, restore, usage, and the server's refusals |

The skill picks the task from the codebase and the request (`SKILL.md` §0). An app on V1 that also wants subscriptions gets A first, then B.

> **Renamed.** This skill was `thinkar-api-v1-to-v2-migration` (folder `v2-migration-skill/`, Cursor rule `thinkar-v2-migration.mdc`). If you installed the old one, see "Moving from the old skill" below. Its migration rules are unchanged, apart from the V1 `subscription` object, which is now deprecated.

The same instructions ship in three formats, so every agent reads the same rules:

| File | Read by |
|---|---|
| `SKILL.md` | Claude Code (Agent Skills format). **Source of truth** |
| `AGENTS.md` | OpenAI Codex, and any agent that follows the `AGENTS.md` convention (e.g. Gemini CLI, Aider, Copilot agents, Windsurf) |
| `.cursor/rules/thinkar-api-v2.mdc` | Cursor |
| `references/` | All of them (below) |

| Reference | Task |
|---|---|
| `references/v2-technical-inventory.md` | Both: how V2 works |
| `references/migration/api-v1-to-v2-migration-guide.md` | A: the migration guide (primary) |
| `references/migration/v1-to-v2-migration-analysis.md` | A: field-by-field diffs |
| `references/migration/v1-api-endpoints.md` | A: how V1 works |
| `references/migration/ota-tool-v2.md` | A: the internal OTA tool only |
| `references/subscriptions/v2-subscription-integration-guide.md` | B: the subscription guide (primary) |
| `references/subscriptions/v2-subscription-admin-guide.md` | B: the store and portal set-up (for people, not code) |

## Install

### With the `skills` CLI (recommended)
You need Node.js (`node --version`, `npm --version`). From the root of your project, run:
```bash
npx skills add https://github.com/ThinkAR-PTE-LTD/v2-migration-skill --skill thinkar-api-v2
```
1. Choose the coding agent(s) to install it for (Claude Code, Codex, Cursor, …).
2. Choose **Symlink** (recommended) or **Copy**.
3. Wait for the message that the skill was installed.

Useful flags:

| Flag | What it does |
|---|---|
| `-g`, `--global` | Install for your user (every project), not just this project |
| `-a <agent>` | Pick the agent without the prompt, e.g. `-a claude-code`. Repeat it for more agents |
| `-y`, `--yes` | Skip the confirmation prompts |

```bash
# Example: Claude Code only, every project, no prompts
npx skills add https://github.com/ThinkAR-PTE-LTD/v2-migration-skill --skill thinkar-api-v2 -g -a claude-code -y
```

Then open your coding agent and ask it to "use the thinkar-api-v2 skill" (see `ThinkAR_API_V2_Skill_Guide.html` for ready-made prompts).

### Update the skill
The skill changes when the API changes, so update it before you start a new migration or subscription task.
```bash
npx skills check                    # is a newer version out? (shows the diff link)
npx skills update thinkar-api-v2    # update this skill to the latest version
```
- `npx skills update` with no name updates every installed skill.
- Add `-g` if you installed it with `-g`, so it updates the global copy.
- `npx skills list` shows what is installed, and from where.

### Moving from the old skill
The skill used to be called `thinkar-api-v1-to-v2-migration`. `update` doesn't follow a renamed skill, so remove the old one and add the new one:
```bash
npx skills remove thinkar-api-v1-to-v2-migration
npx skills add https://github.com/ThinkAR-PTE-LTD/v2-migration-skill --skill thinkar-api-v2
```
Use the same `-g` / `-a` flags you used the first time. Then run `npx skills list` and check that only `thinkar-api-v2` is listed.

### Without the CLI

#### Claude Code
Copy the folder into a skills directory:
```bash
# for one project
mkdir -p <project>/.claude/skills && cp -R thinkar-api-v2-skill <project>/.claude/skills/thinkar-api-v2
# or for every project
mkdir -p ~/.claude/skills && cp -R thinkar-api-v2-skill ~/.claude/skills/thinkar-api-v2
```
Claude loads the skill automatically when the task matches. You can also ask: "use the thinkar-api-v2 skill".

#### Codex (and other AGENTS.md agents)
```bash
cp -R thinkar-api-v2-skill <project>/thinkar-api-v2-skill
```
- If the project has **no** `AGENTS.md`, copy it to the root: `cp <project>/thinkar-api-v2-skill/AGENTS.md <project>/AGENTS.md`.
- If the project **already has** an `AGENTS.md`, add this line to it:
  `For ThinkAR API V2 work (V1 → V2 migration, or adding subscriptions), follow thinkar-api-v2-skill/AGENTS.md.`

#### Cursor
```bash
cp -R thinkar-api-v2-skill <project>/thinkar-api-v2-skill
mkdir -p <project>/.cursor/rules && cp <project>/thinkar-api-v2-skill/.cursor/rules/thinkar-api-v2.mdc <project>/.cursor/rules/
```
- The rule is "agent requested" (`alwaysApply: false`): Cursor attaches it when the task mentions the migration or subscriptions.
- To force it, mention `@thinkar-api-v2` in chat, or set `alwaysApply: true`.

#### Any other model or tool
Paste or attach `AGENTS.md` (plain Markdown, no tool-specific syntax) and the `references/` folder.

## Maintaining the skill (for its authors)
1. Edit the docs in `migrate-doc/docs/` (same layout as `references/`), and `SKILL.md` here if the rules change.
2. Run:
   ```bash
   python3 scripts/sync.py          # copies every doc from ../docs into references/ and regenerates AGENTS.md + the Cursor rule
   ```
   It warns about any file in `references/` that has no source doc.
3. Never edit `references/`, `AGENTS.md` or the `.mdc` file by hand. They are generated.
4. Rebuild the HTML handbook: `cd ../html/build && npm install && npm run build`.
5. Keep each doc's "Checked against" line up to date with the API commit you checked.

## What the skill makes the agent do
**A. Migrate V1 → V2**
1. Find every V1 touchpoint (search patterns are included).
2. Map each one using the verified endpoint matrix. Unmapped items are never invented.
3. Migrate in a fixed order: configuration → auth (adding the app's `x-app-key`) → error parser → user → devices → firmware → app update → live agent → live translation.
4. Leave `TODO(v2-migration)` for the open items (`SKILL.md` §A7.1), instead of guessing, and apply the answers for the resolved items (§A7.2).
5. Build, lint and test, then finish with a standard migration report.

**B. Add V2 subscriptions**
1. Find the store, plan and header touchpoints, and settle which app it is and its app key.
2. Add the sign-in and device headers, the error codes, and the plan and usage state.
3. Build the plans screen and the purchase flow: check → payment sheet → send to the server → finish only after the server's OK, with launch replay and restore.
4. Handle the server's refusals on HTTP, Socket.IO and WebSockets.
5. Leave `TODO(v2-subscriptions)` for missing set-up values (keys, product IDs), then build, lint, test and report, including the store set-up still to do.
