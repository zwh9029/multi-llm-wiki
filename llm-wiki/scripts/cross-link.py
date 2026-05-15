#!/usr/bin/env python3
"""
cross-link.py — Cross-wiki relationship discovery and cross-index maintenance.

Usage:
    python3 cross-link.py <project-root> [--suggest]

Modes:
    --scan (default)  Scan all wikis and report cross-reference opportunities
    --suggest         Scan + write 🟡 待确认 entries to cross-index.md where
                      explicit cross-wiki links are found but not yet indexed

Examples:
    python3 cross-link.py ~/wikis
    python3 cross-link.py . --suggest

What it detects:
    1. Explicit cross-wiki wikilinks in concept pages (../<wiki>/wiki/concepts/...)
    2. CLAUDE.md routing table entries referencing other wikis
    3. cross-index.md consistency (two-way awareness)
    4. Missing cross-index entries for detected cross-wiki links

What it WON'T do:
    - Semantic keyword matching (that's the LLM's job during ingest)
    - Auto-confirm entries (that's the human's job during compile)
    - Modify concept pages or CLAUDE.md
"""

import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# Regex patterns
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
CROSS_LINK_RE = re.compile(r"\.\./([^/]+)/wiki/concepts/([^\]]+)")


def find_wikis(root: Path) -> dict[str, Path]:
    """Find all wiki directories (must have CLAUDE.md + wiki/cross-index.md)."""
    wikis: dict[str, Path] = {}
    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.startswith(".") or entry.name.startswith("_"):
            continue
        if (entry / "CLAUDE.md").exists() and (entry / "wiki" / "cross-index.md").exists():
            wikis[entry.name] = entry
    return wikis


def parse_routing_table(claude_text: str, wiki_name: str, all_wikis: dict[str, Path]) -> list[dict]:
    """Extract routing table entries from CLAUDE.md's ## 跨知识库引用 section."""
    entries = []
    # Find the cross-wiki routing section
    section_match = re.search(
        r"## 跨知识库引用\s*\n(.*?)(?=\n## [^#]|\Z)",
        claude_text, re.DOTALL
    )
    if not section_match:
        return entries

    section = section_match.group(1)
    # Find the markdown table
    table_match = re.search(
        r"\|[^|\n]*\|[^|\n]*\|[^|\n]*\|[^|\n]*\|\s*\n\|[-| ]+\|\s*\n((?:\|.*\|\s*\n?)+)",
        section, re.DOTALL
    )
    if not table_match:
        return entries

    rows = table_match.group(1).strip().split("\n")
    for row in rows:
        cells = [c.strip() for c in row.split("|") if c.strip()]
        if len(cells) >= 2 and cells[0] not in ("关键词",) and not cells[0].startswith("*("):
            target_wiki = cells[1] if len(cells) > 1 else ""
            target_page = cells[2] if len(cells) > 2 else ""
            if target_wiki and target_wiki in all_wikis:
                entries.append({
                    "keyword": cells[0],
                    "target_wiki": target_wiki,
                    "target_page": target_page,
                    "source": f"{wiki_name}/CLAUDE.md"
                })

    return entries


def parse_cross_index(filepath: Path) -> dict:
    """Parse cross-index.md and return structured data."""
    if not filepath.exists():
        return {"active": [], "passive": []}

    text = filepath.read_text(encoding="utf-8")

    result = {"active": [], "passive": []}

    # Parse "本 Wiki 主动引用其他的" table
    active_section = re.search(
        r"## 本 Wiki 主动引用其他的\s*\n(.*?)(?=\n## |\Z)",
        text, re.DOTALL
    )
    if active_section:
        table_match = re.search(
            r"\|[^|\n]*\|[^|\n]*\|[^|\n]*\|[^|\n]*\|\s*\n\|[-| ]+\|\s*\n((?:\|.*\|\s*\n?)+)",
            active_section.group(1), re.DOTALL
        )
        if table_match:
            rows = table_match.group(1).strip().split("\n")
            for row in rows:
                cells = [c.strip() for c in row.split("|") if c.strip()]
                if len(cells) >= 3 and cells[0] not in ("本 Wiki 概念",) and not cells[0].startswith("*("):
                    result["active"].append({
                        "source_concept": cells[0],
                        "target_wiki": cells[1] if len(cells) > 1 else "",
                        "target_concept": cells[2] if len(cells) > 2 else "",
                        "description": cells[3] if len(cells) > 3 else "",
                    })

    # Parse "其他 Wiki 引用本 Wiki 的" table
    passive_section = re.search(
        r"## 其他 Wiki 引用本 Wiki 的\s*\n(.*?)(?=\n## |\Z)",
        text, re.DOTALL
    )
    if passive_section:
        table_match = re.search(
            r"\|[^|\n]*\|[^|\n]*\|[^|\n]*\|[^|\n]*\|\s*\n\|[-| ]+\|\s*\n((?:\|.*\|\s*\n?)+)",
            passive_section.group(1), re.DOTALL
        )
        if table_match:
            rows = table_match.group(1).strip().split("\n")
            for row in rows:
                cells = [c.strip() for c in row.split("|") if c.strip()]
                if len(cells) >= 3 and cells[0] not in ("引用方 Wiki",) and not cells[0].startswith("*("):
                    result["passive"].append({
                        "referrer_wiki": cells[0],
                        "referenced_concept": cells[1] if len(cells) > 1 else "",
                        "description": cells[2] if len(cells) > 2 else "",
                        "status": cells[3] if len(cells) > 3 else "🟡 待确认",
                    })

    return result


def find_cross_wiki_links(wiki_path: Path, wiki_name: str, all_wikis: dict[str, Path]) -> list[dict]:
    """Scan concept pages for explicit cross-wiki wikilinks."""
    links = []
    concepts_dir = wiki_path / "wiki" / "concepts"
    if not concepts_dir.exists():
        return links

    for md_file in concepts_dir.rglob("*.md"):
        text = md_file.read_text(encoding="utf-8")
        rel_path = str(md_file.relative_to(wiki_path))

        # Find wikilinks with cross-wiki paths like [[../other-wiki/wiki/concepts/...]]
        for link in WIKILINK_RE.findall(text):
            cross = CROSS_LINK_RE.match(link.strip())
            if cross:
                target_wiki = cross.group(1)
                target_page = cross.group(2)
                if target_wiki in all_wikis:
                    links.append({
                        "source_file": rel_path,
                        "source_wiki": wiki_name,
                        "target_wiki": target_wiki,
                        "target_page": target_page,
                        "full_link": link.strip(),
                    })

    return links


def is_in_cross_index(link: dict, cross_index_data: dict) -> bool:
    """Check if a cross-wiki link is already recorded in cross-index."""
    for entry in cross_index_data.get("active", []):
        if (entry["target_wiki"] == link["target_wiki"] and
                entry["target_concept"] == link["target_page"]):
            return True
    return False


def write_suggested_entries(wiki_path: Path, new_links: list[dict], existing_data: dict):
    """Append 🟡 entries to cross-index.md for newly detected links."""
    cross_index_path = wiki_path / "wiki" / "cross-index.md"
    if not cross_index_path.exists():
        print(f"  ✗ {cross_index_path} not found — skipping")
        return

    text = cross_index_path.read_text(encoding="utf-8")
    # Only write new entries not already in the file
    lines_to_add = []
    for link in new_links:
        if not is_in_cross_index(link, existing_data):
            lines_to_add.append(
                f"| {link['source_file'].rsplit('/', 1)[-1].replace('.md', '')} "
                f"| {link['target_wiki']} "
                f"| {link['target_page']} "
                f"| *(待确认)* |"
            )

    if lines_to_add:
        # Find insertion point: after the header row of "本 Wiki 主动引用其他的" table
        insert_marker = "| *(待 ingest/compile 时自动发现)* |"
        if insert_marker in text:
            new_text = text.replace(
                insert_marker,
                insert_marker + "\n" + "\n".join(lines_to_add)
            )
            cross_index_path.write_text(new_text, encoding="utf-8")
            print(f"  + Added {len(lines_to_add)} 🟡 entry/entries to {wiki_path.name}/wiki/cross-index.md")
        else:
            print(f"  ⚠ Could not find insertion point in {wiki_path.name}/wiki/cross-index.md")
    else:
        print(f"  (no new entries to add for {wiki_path.name})")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    root = Path(sys.argv[1])
    mode = "scan"
    if len(sys.argv) > 2 and sys.argv[2] == "--suggest":
        mode = "suggest"

    if not root.is_dir():
        print(f"ERROR: '{root}' is not a directory", file=sys.stderr)
        sys.exit(1)

    # ── Step 1: find all wikis ──────────────────────────────────────────────
    wikis = find_wikis(root)
    if not wikis:
        print("No wikis found in this directory.")
        print("Each wiki must have at least: CLAUDE.md + wiki/cross-index.md")
        sys.exit(1)

    print(f"\nFound {len(wikis)} wiki(s):")
    for name, path in wikis.items():
        print(f"  {name}/  →  {path}")
    print()

    # ── Step 2: collect data from each wiki ─────────────────────────────────
    all_data: dict = {}
    for name, path in wikis.items():
        claude_path = path / "CLAUDE.md"
        claude_text = claude_path.read_text(encoding="utf-8") if claude_path.exists() else ""
        cross_index_data = parse_cross_index(path / "wiki" / "cross-index.md")
        routing_entries = parse_routing_table(claude_text, name, wikis)
        cross_links = find_cross_wiki_links(path, name, wikis)

        all_data[name] = {
            "path": path,
            "routing_entries": routing_entries,
            "cross_index": cross_index_data,
            "cross_links": cross_links,
        }

    # ── Step 3: report per-wiki cross-reference state ────────────────────────
    for name, data in all_data.items():
        ci = data["cross_index"]
        active_count = len(ci["active"])
        passive_count = len(ci["passive"])
        yellow_active = sum(1 for e in ci["active"] if "待确认" in e.get("description", ""))
        yellow_passive = sum(1 for e in ci["passive"] if "待确认" in e.get("status", ""))
        routing_count = len(data["routing_entries"])
        page_links = data["cross_links"]

        print(f"── {name}/ ──")
        print(f"  cross-index.md: {active_count} active ref(s), {passive_count} passive ref(s)")
        if yellow_active + yellow_passive > 0:
            print(f"                   ⚠ {yellow_active + yellow_passive} 🟡 unconfirmed")

        if routing_count > 0:
            print(f"  CLAUDE routing:  {routing_count} entry/entries")
            for re_entry in data["routing_entries"]:
                print(f"    '{re_entry['keyword']}' → {re_entry['target_wiki']}/{re_entry['target_page']}")

        # Show explicit cross-wiki links found in concept pages
        if page_links:
            print(f"  Concept pages:   {len(page_links)} cross-wiki link(s) detected")
            missing = [l for l in page_links if not is_in_cross_index(l, ci)]
            if missing:
                print(f"                   ⚠ {len(missing)} NOT in cross-index.md")
                for ml in missing:
                    print(f"    {ml['source_file']} → [[../{ml['target_wiki']}/wiki/concepts/{ml['target_page']}]]")
            else:
                print(f"                   ✅ all recorded in cross-index.md")
        else:
            print(f"  Concept pages:   no cross-wiki links detected")

        print()

    # ── Step 4: cross-consistency check ──────────────────────────────────────
    print("── Cross-Consistency ──")
    inconsistencies = 0
    for name_a, data_a in all_data.items():
        for entry in data_a["cross_index"]["active"]:
            target = entry["target_wiki"]
            if target in all_data:
                # Check if target wiki knows about this reference
                target_passive = all_data[target]["cross_index"]["passive"]
                known = any(
                    p["referrer_wiki"] == name_a and
                    p["referenced_concept"] == entry["target_concept"]
                    for p in target_passive
                )
                if not known:
                    print(f"  {name_a} → {target}/{entry['target_concept']}: "
                          f"referenced by '{name_a}' but NOT in {target}'s passive list")
                    inconsistencies += 1

    if inconsistencies == 0:
        print("  ✅ All active references have matching passive entries in target wikis")
    print()

    # ── Step 5: suggest mode — write 🟡 entries ──────────────────────────────
    if mode == "suggest":
        print("── Suggest Mode ──")
        for name, data in all_data.items():
            new_links = [
                l for l in data["cross_links"]
                if not is_in_cross_index(l, data["cross_index"])
            ]
            if new_links:
                write_suggested_entries(
                    data["path"], new_links, data["cross_index"]
                )
            else:
                print(f"  {name}/ — no new links to suggest")
        print()
        print("Next step: run compile on each wiki to review 🟡 entries with your LLM.")
        print("  Example prompt: 'compile — review cross-index.md 🟡 entries'")

    # ── Summary ─────────────────────────────────────────────────────────────
    total_active = sum(len(d["cross_index"]["active"]) for d in all_data.values())
    total_passive = sum(len(d["cross_index"]["passive"]) for d in all_data.values())
    total_page_links = sum(len(d["cross_links"]) for d in all_data.values())
    total_routing = sum(len(d["routing_entries"]) for d in all_data.values())

    print(f"{'─' * 40}")
    print(f"Total: {len(wikis)} wiki(s), {total_active} cross-index active entries, "
          f"{total_passive} passive entries")
    print(f"       {total_routing} CLAUDE routing entries, {total_page_links} concept page cross-links")
    print(f"       {inconsistencies} cross-consistency issue(s)")
    print()


if __name__ == "__main__":
    main()
