#!/usr/bin/env python3
"""Check the language switcher, content structure and local links of all NeGNU SHUE wiki editions."""
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
WIKI = ROOT / "docs/wiki"
BUNDLE = ROOT / "aprime-agent-handoff"
PROPOSAL = ROOT / "handoff/PROPOSED-RUNNING-POD-v2-2026-11-09"
LANGUAGES = {"ru": "Русский", "en": "English", "zh-CN": "简体中文"}
SUMMARIES = {"ru": "На других языках", "en": "In other languages", "zh-CN": "其他语言"}
COMPANIONS = {
    BUNDLE / "payload/scripts/security/testdata/spki-lab/README.md": "spki-bundle",
    BUNDLE / "verification/README.md": "bundle-verification",
    PROPOSAL / "README.md": "running-pod-proposal",
}
GUIDE_TREES = {"docs", "conformance", "scripts", "k8s", "internal", "sql", "formal", "handoff"}
EDITION = re.compile(r"\.(ru|en|zh-CN)\.md$")
LINK = re.compile(r"\[([^\]\n]*)\]\(([^()\s]+(?:\([^()\n]*\)[^()\s]*)?)(?:\s+\"[^\"\n]*\")?\)")
FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})([^\n]*)\n(.*?)^ {0,3}\2[ \t]*$", re.M | re.S)
ANCHOR = re.compile(r'<a (?:id|name)="([^"]+)"')
MENU = re.compile(r"\A# [^\n]+\n\n<details>\s*<summary>([^<\n]+)</summary>\s*(.*?)\s*</details>", re.S)
RECORD = '<a id="record"></a>'
HEADINGS = re.compile(r"^(#{1,6})\s+(.+)$", re.M)
LABELS = set(LANGUAGES.values())


def document_groups():
    """Discover page families from Git, including working-tree additions and archived companions.

    The original filename is the canonical edition. Its two translated siblings
    carry locale suffixes. Some topics, including the root runbook and reference
    chapters, name all three locales explicitly.
    """
    data = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT)
    groups = defaultdict(dict)
    modules = set()
    seen_readmes = 0
    required_records = set()
    for raw in data.split(b"\0"):
        if not raw:
            continue
        rel = Path(raw.decode())
        if rel.suffix != ".md" or rel.name in {"AGENTS.md", "AGENT_PROMPT.md"}:
            continue
        page = ROOT / rel
        is_readme = rel.name.startswith("README")
        seen_readmes += int(is_readme)
        if page in COMPANIONS:
            modules.add(WIKI / "archive-guides" / (COMPANIONS[page] + ".md"))
            continue
        if not is_readme and (rel.parts[0] == BUNDLE.name or
                (rel.parts[0] == "handoff" and (re.search(r"20\d{2}-\d{2}-\d{2}", str(rel)) or "AGENT" in rel.name))):
            required_records.add(WIKI / "records" / rel)
            continue
        if not is_readme and rel.parts[0] not in GUIDE_TREES and not rel.name.startswith("RUNBOOK."):
            continue
        match = EDITION.search(page.name)
        base = page.with_name(EDITION.sub(".md", page.name))
        groups[base][match[1] if match else "base"] = page
        if is_readme and base.parent != ROOT:
            modules.add(base)
    for base in required_records:
        groups.setdefault(base, {})
    return groups, modules, seen_readmes


def resolve_editions(base, found, errors):
    """Assign the canonical filename to the missing locale and require all three files."""
    editions = {lang: path for lang, path in found.items() if lang in LANGUAGES}
    if "base" in found:
        missing = [lang for lang in LANGUAGES if lang not in editions]
        if len(missing) == 1:
            editions[missing[0]] = found["base"]
    if set(editions) != LANGUAGES.keys() or len(found) != 3:
        errors.append(f"{base.relative_to(ROOT)}: require exactly one file for each language")
        return {}
    return editions


@lru_cache(maxsize=None)
def anchors(path):
    """Collect explicit stable section identifiers and the heading slugs GitHub can resolve."""
    source = FENCE.sub("", path.read_text())
    result = set(ANCHOR.findall(source))
    seen = Counter()
    for _, heading in HEADINGS.findall(source):
        words = LINK.sub(lambda m: m[1], heading).lower()
        slug = "".join(c for c in words if c.isalnum() or c in " -_" or unicodedata.category(c) in {"Mn", "Mc"}).replace(" ", "-")
        result.add(slug if seen[slug] == 0 else f"{slug}-{seen[slug]}")
        seen[slug] += 1
    return result


def local_targets(page, source, errors):
    """Resolve local paths and exact section or line fragments without network access."""
    for _, link in LINK.findall(source):
        url = urlsplit(link)
        if url.scheme or url.netloc:
            continue
        target = (page.parent / unquote(url.path)).resolve() if url.path else page
        fragment = unquote(url.fragment)
        if not target.is_relative_to(ROOT) or not target.exists():
            errors.append(f"{page.relative_to(ROOT)}: missing local target {link}")
        elif fragment:
            if re.fullmatch(r"L\d+", fragment):
                if not target.is_file() or not 1 <= int(fragment[1:]) <= len(target.read_text().splitlines()):
                    errors.append(f"{page.relative_to(ROOT)}: invalid line {link}")
            elif not target.is_file() or fragment not in anchors(target):
                errors.append(f"{page.relative_to(ROOT)}: missing section {link}")
        yield target, fragment


def pinned_digests():
    """Read the artifact manifests so a translated companion can coexist with byte-pinned originals."""
    listing = {}
    for line in (BUNDLE / "SHA256SUMS").read_text().splitlines():
        value, name = line.split(maxsplit=1)
        listing[BUNDLE / name] = value
    listing[PROPOSAL / "README.md"] = json.loads((PROPOSAL / "manifest.json").read_text())["README.md"].removeprefix("sha256:")
    return {path: listing[path] for path in COMPANIONS}


def check_menu(page, lang, editions, source, errors):
    """Require one header selector pointing straight to the two siblings of this exact article."""
    menu = MENU.match(source)
    expected = {(label, editions[key].name) for key, label in LANGUAGES.items() if key != lang}
    if not menu:
        errors.append(f"{page.relative_to(ROOT)}: missing language selector immediately below the title")
        return source
    choices = LINK.findall(menu[2])
    if (menu[1] != SUMMARIES[lang] or set(choices) != expected or len(choices) != 2
            or menu[2].count("**" + LANGUAGES[lang] + "**") != 1):
        errors.append(f"{page.relative_to(ROOT)}: incorrect same-article language choices")
    remaining = source[menu.end():]
    if (any(label in LABELS for label, _ in LINK.findall(remaining)) or
            any("<summary>" + label + "</summary>" in remaining for label in SUMMARIES.values()) or
            any(name in {"ru", "en", "zh-cn"} for name in ANCHOR.findall(remaining))):
        errors.append(f"{page.relative_to(ROOT)}: extra language selector or inline language edition")
    return remaining


def check_article_language(page, lang, article, errors):
    """Detect an untranslated body or prose paragraph without counting code and paths."""
    text = LINK.sub(lambda match: match[1], article)
    text = re.sub(r"(`+)[^`\n]*?\1|<[^>\n]+>|https?://\S+|^\[[^]]+\]:.*$", "", text, flags=re.M)
    scripts = {"ru": r"[А-Яа-яЁё]", "en": r"[A-Za-z]", "zh-CN": r"[\u3400-\u9fff]"}
    if not re.search(scripts[lang], text):
        errors.append(f"{page.relative_to(ROOT)}: body lacks text in the selected language")
        return
    for line in text.splitlines():
        cyrillic = re.findall(r"[А-Яа-яЁё]{2,}", line)
        han = re.findall(scripts["zh-CN"], line)
        english = re.findall(r"\b(?:the|and|with|from|this|which|must|should|their|to|that|is|will)\b", line, re.I)
        if (lang != "ru" and len(cyrillic) >= 4 or lang != "zh-CN" and len(han) >= 8
                or lang == "zh-CN" and not han and len(english) >= 4):
            errors.append(f"{page.relative_to(ROOT)}: prose paragraph appears to be in another language")
            return


def content_shape(source, protocol):
    """Compare stable sections and samples, and check prose blocks in detailed module protocols.

    Executable examples must have identical bytes. Mermaid node labels can be
    translated. Counts of paragraphs, list items and table rows catch missing
    content even when an edition keeps its headings.
    """
    blocks = FENCE.findall(source)
    samples = [(kind.strip(), body if kind.strip() not in {"mermaid", "text"} else "") for _, _, kind, body in blocks]
    text = FENCE.sub("", source)
    structure = (ANCHOR.findall(text), [level for level, _ in HEADINGS.findall(text)], samples)
    body = MENU.sub("", text).strip()
    if protocol:
        introduction, separator, detail = body.partition(RECORD)
        if not separator or not detail.strip():
            return structure + ("missing protocol",)
        return structure + (prose_shape(introduction), prose_shape(detail))
    return structure + (prose_shape(body),)


def prose_shape(text):
    """Record paragraph count, table width per row and the number of list entries."""
    paragraphs = re.split(r"\n\s*\n", text.strip())
    widths = []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            without_code = re.sub(r"(`+).*?\1", "", line)
            widths.append(len(re.findall(r"(?<!\\)\|", without_code)))
    entries = len(re.findall(r"^\s*(?:[-*+]|\d+[.)])\s+", text, re.M))
    return len(paragraphs), widths, entries


def check():
    """Validate every edition and report the observed page, index, diagram and link counts."""
    groups, modules, readmes = document_groups()
    errors = []
    counts = Counter()
    by_lang = defaultdict(set)
    registry = {}
    for base, found in groups.items():
        editions = resolve_editions(base, found, errors)
        if editions:
            registry[base] = editions
            if base in modules:
                for lang, path in editions.items():
                    by_lang[lang].add(path)
    for path, digest in pinned_digests().items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            errors.append(f"{path.relative_to(ROOT)}: pinned README has changed")
    locales = {path: lang for editions in registry.values() for lang, path in editions.items()}
    for base, editions in sorted(registry.items()):
        shapes = {}
        for lang, page in editions.items():
            if not page.is_file():
                errors.append(f"{page.relative_to(ROOT)}: missing edition")
                continue
            source = page.read_text()
            prose = FENCE.sub("", source)
            article = check_menu(page, lang, editions, prose, errors)
            if re.search(r"^ {0,3}(?:`{3,}|~{3,})", prose, re.M):
                errors.append(f"{page.relative_to(ROOT)}: unclosed code fence")
            for _, _, kind, body in FENCE.findall(source):
                if kind.strip() in {"sh", "bash", "python", "sql"} and re.search(
                        r"^ {0,3}(?:`{3,}|~{3,})(?:sh|bash|python|sql)\s*$", body, re.M):
                    errors.append(f"{page.relative_to(ROOT)}: a second sample starts inside an executable block")
            check_article_language(page, lang, article, errors)
            targets = list(local_targets(page, prose, errors))
            for label, link in LINK.findall(article):
                url = urlsplit(link)
                if not url.scheme and not url.netloc and url.path:
                    linked = (page.parent / unquote(url.path)).resolve()
                    if linked in locales and locales[linked] != lang:
                        errors.append(f"{page.relative_to(ROOT)}: body link opens a different language: {link}")
            counts["local_links"] += len(targets)
            counts["active_pages"] += 1
            counts["diagrams"] += sum(kind.strip() == "mermaid" for _, _, kind, _ in FENCE.findall(source))
            if base == WIKI / "modules.md":
                entries = Counter(p for p, _ in targets if p in by_lang[lang])
                if set(entries) != by_lang[lang] or any(n != 1 for n in entries.values()):
                    errors.append(f"{page.relative_to(ROOT)}: directory must link once to every module in its own language")
            if base == WIKI / "records.md":
                expected = {ed[lang] for record, ed in registry.items() if record.is_relative_to(WIKI / "records")}
                if Counter(path for path, _ in targets if path in expected) != Counter(expected):
                    errors.append(f"{page.relative_to(ROOT)}: missing or duplicate translated record")
            if base in modules and RECORD not in article:
                errors.append(f"{page.relative_to(ROOT)}: missing detailed module protocol")
            shapes[lang] = content_shape(source, base in modules)
        if len(shapes) == 3 and any(s != shapes["ru"] for s in shapes.values()):
            errors.append(f"{base.relative_to(ROOT)}: editions differ in sections, samples or protocol structure")
    return {"repository_readmes": readmes, "module_articles": len(modules), "topics": len(registry),
            "record_articles": sum(base.is_relative_to(WIKI / "records") for base in registry),
            "hash_pinned_companions": len(COMPANIONS), **counts, "errors": errors}


if __name__ == "__main__":
    result = check()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(bool(result["errors"]))
