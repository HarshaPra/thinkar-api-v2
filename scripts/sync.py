#!/usr/bin/env python3
"""Refresh references/ from the docs folder, and regenerate AGENTS.md and the
Cursor rule from SKILL.md.

Usage (from the skill folder):  python3 scripts/sync.py [path/to/docs]
The docs folder defaults to ../docs (migrate-doc/docs). Every .md file in it is
copied into references/ at the same relative path, e.g.
docs/subscriptions/x.md -> references/subscriptions/x.md.
"""
import pathlib, shutil, sys

root = pathlib.Path(__file__).resolve().parent.parent
src = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else root.parent / "docs").expanduser().resolve()

if not src.is_dir():
    sys.exit(f"No docs folder at {src}")

copied = []
for doc in sorted(src.rglob("*.md")):
    rel = doc.relative_to(src)
    dest = root / "references" / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(doc, dest)
    copied.append(str(rel))

# A reference with no source doc is stale: report it, never delete it silently.
known = set(copied)
for ref in sorted((root / "references").rglob("*.md")):
    rel = str(ref.relative_to(root / "references"))
    if rel not in known:
        print(f"warning: references/{rel} has no source in {src}")

body = (root / "SKILL.md").read_text().split("---\n", 2)[2].lstrip("\n")
note = ("> **Paths:** `references/...` below means the `references/` folder of this skill. "
        "If you installed the skill into a project as `thinkar-api-v2-skill/`, read them at "
        "`thinkar-api-v2-skill/references/...`.\n\n")
anchor = "## Reference documents"
if anchor not in body:
    sys.exit(f"SKILL.md has no '{anchor}' heading")
body = body.replace(anchor, note + anchor, 1)
banner = "<!-- Generated from SKILL.md — edit SKILL.md, then regenerate (see README.md). -->\n"

(root / "AGENTS.md").write_text(banner + body)

desc = ("Use for client code on ThinkAR API V2, either migrating from API V1 (/api/v1, JWT + refresh, "
        "terminals, translate_v2) to V2 (/v2, session token, devices), or adding V2 plans and "
        "subscriptions (x-app-key, x-device-id, /v2/me/plans, /v2/me/subscription, App Store and "
        "Google Play purchases, restore, quota refusals).")
rules = root / ".cursor" / "rules"
rules.mkdir(parents=True, exist_ok=True)
(rules / "thinkar-api-v2.mdc").write_text(
    f"---\ndescription: {desc}\nglobs:\nalwaysApply: false\n---\n" + banner + body)

print(f"Copied {len(copied)} docs from {src}:")
for rel in copied:
    print(f"  references/{rel}")
print("Regenerated AGENTS.md and .cursor/rules/thinkar-api-v2.mdc")
