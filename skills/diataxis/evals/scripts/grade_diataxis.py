#!/usr/bin/env python3
"""Deterministic scorer for the Diataxis skill evaluation suite.

Protocol: ``agore-eval.grader/v1`` command scorer. Reads one JSON request from
stdin (``case``, ``final``, ``answer``, ``workspace``, ``trajectory``,
``usage``) and writes one JSON result to stdout.

The output carries both the task's compact fields (``score``, ``pass``,
``reason``, ``details``) and the current agore-eval command scorer fields
(``value``, ``label``, ``status``, ``dimension``, ``rationale``,
``confidence``) so it works with either consumer.

The checks are intentionally mechanical and token-free. They verify:

* Diataxis four-quadrant splitting and quadrant separation anti-patterns.
* Tutorial / How-to / list-limit hard rules.
* Reference facts against fixture source-of-truth files (no invented flags or
  fields, required real parameters and defaults present).
* Do-Not-Overapply restraint for a one-line mechanical bugfix.
* Final reply structure (clear classification and change summary).
"""

from __future__ import annotations

import json
import posixpath
import re
import sys
from pathlib import Path
from typing import Any

PASS_THRESHOLD = 0.8
SCRIPT_DIR = Path(__file__).resolve().parent
EVALS_DIR = SCRIPT_DIR.parent
FIXTURES_DIR = EVALS_DIR / "fixtures"

MODE_MIXED = "mixed-readme"
MODE_EXPAND = "docs-expansion"
MODE_BOUNDARY = "code-bugfix-boundary"

IGNORED_DIR_NAMES = {".git", ".agore-eval", "__pycache__", ".pytest_cache", ".mypy_cache"}
FORBIDDEN_TUTORIAL_RE = re.compile(
    r"(?i)\b(?:you will learn|this tutorial will teach you)\b"
)


# ---------------------------------------------------------------------------
# Small filesystem and markdown helpers
# ---------------------------------------------------------------------------


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def is_ignored_part(part: str) -> bool:
    """Skip VCS, cache, and hidden harness/tool directories."""
    return part in IGNORED_DIR_NAMES or part.startswith(".")


def collect_files(root: Path) -> dict[str, str]:
    """Return workspace-relative POSIX path -> decoded text."""
    files: dict[str, str] = {}
    if not root.is_dir():
        return files
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(root).parts
        if any(is_ignored_part(part) for part in rel_parts):
            continue
        rel = "/".join(rel_parts)
        files[rel] = read_text(path)
    return files


def collect_dirs(root: Path) -> set[str]:
    dirs: set[str] = set()
    if not root.is_dir():
        return dirs
    for path in root.rglob("*"):
        if not path.is_dir():
            continue
        rel_parts = path.relative_to(root).parts
        if any(is_ignored_part(part) for part in rel_parts):
            continue
        dirs.add("/".join(rel_parts))
    return dirs


def load_baseline(fixture: str | None) -> dict[str, str]:
    if not fixture:
        return {}
    root = FIXTURES_DIR / fixture
    return collect_files(root)


def first_h1(text: str) -> str:
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                start = index + 1
                break
    in_fence = False
    for line in lines[start:]:
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.match(r"^#\s+\S", line):
            return line.strip()
    return ""


def h1_title(text: str) -> str:
    line = first_h1(text)
    return re.sub(r"^#\s+", "", line).strip()


def strong_heading(kind: str, title: str) -> bool:
    low = title.lower()
    if kind == "tutorial":
        return bool(re.search(r"\b(tutorial|lesson|getting started|quickstart)\b", low))
    if kind == "how-to":
        return bool(re.match(r"how to\s+(?!guides?\b)\S", low))
    if kind == "reference":
        return "reference" in low
    if kind == "explanation":
        return bool(re.match(r"(about|understanding|why)\b", low))
    return False


def classify_markdown(rel: str, text: str) -> str:
    """Classify a markdown document into one Diataxis quadrant or landing."""
    path = Path(rel)
    low = rel.lower()
    base = path.name.lower()
    parts = [p.lower() for p in path.parts]
    title = h1_title(text)

    kind: str | None = None
    if any(re.search(r"how[-_]?to", part) for part in parts) or any(
        part in {"guide", "guides"} for part in parts
    ):
        kind = "how-to"
    elif any("tutorial" in part for part in parts) or any(
        part in {"quickstart", "getting-started"} for part in parts
    ):
        kind = "tutorial"
    elif any("reference" in part for part in parts):
        kind = "reference"
    elif any("explanation" in part or part in {"concepts"} for part in parts):
        kind = "explanation"

    if low in {"readme.md", "docs/readme.md", "docs/index.md"}:
        return "landing"

    is_landing_name = base in {"readme.md", "index.md"}
    if kind:
        if is_landing_name:
            if strong_heading(kind, title) and len(text.strip()) > 120:
                return kind
            return "landing"
        return kind

    if not is_landing_name:
        for candidate in ("tutorial", "how-to", "reference", "explanation"):
            if strong_heading(candidate, title) and len(text.strip()) > 120:
                return candidate
    return "landing" if is_landing_name else "unknown"


def overlong_lists(text: str, limit: int = 7) -> list[int]:
    """Return lengths of contiguous markdown list groups longer than limit.

    Items are counted per indentation level so a compact top-level list with
    nested sub-bullets is not miscounted as one giant flat list.
    """
    runs: list[int] = []
    counts: dict[int, int] = {}
    in_fence = False
    list_marker = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+")

    def flush() -> None:
        nonlocal counts
        for count in counts.values():
            if count > limit:
                runs.append(count)
        counts = {}

    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            flush()
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = list_marker.match(line)
        if match:
            indent = len(match.group(1).replace("\t", "    "))
            counts[indent] = counts.get(indent, 0) + 1
        elif stripped == "" or re.match(r"^\s{2,}\S", line):
            # Blank lines or indented continuations keep the current group.
            continue
        else:
            flush()
    flush()
    return runs


def term_present(term: str, text: str) -> bool:
    if term.startswith("--") or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", term):
        pattern = r"(?<![A-Za-z0-9_-])" + re.escape(term) + r"(?![A-Za-z0-9_-])"
        return bool(re.search(pattern, text))
    return term in text


def distinct_present(terms: list[str], text: str) -> tuple[list[str], list[str]]:
    seen: list[str] = []
    missing: list[str] = []
    for term in terms:
        if term in seen:
            continue
        seen.append(term)
        if not term_present(term, text):
            missing.append(term)
    return [t for t in seen if t not in missing], missing


# ---------------------------------------------------------------------------
# Source-of-truth parsing
# ---------------------------------------------------------------------------


def parse_cli_spec(spec: dict[str, Any]) -> dict[str, Any]:
    subcommands = spec.get("subcommands") or {}
    flags: dict[str, Any] = {}
    for sub in subcommands.values():
        for flag in (sub or {}).get("flags", []) or []:
            name = str(flag.get("name", ""))
            if name:
                flags[name] = flag.get("default")
    allowed_flags = set(flags)
    for flag in spec.get("global_flags", []) or []:
        name = str(flag.get("name", ""))
        if name:
            allowed_flags.add(name)
    env = spec.get("env") or {}
    defaults: list[str] = []
    for value in list(flags.values()) + [
        entry.get("default") for entry in env.values() if isinstance(entry, dict)
    ]:
        if isinstance(value, bool) or value is None:
            continue
        rendered = str(value)
        if rendered and rendered not in defaults:
            defaults.append(rendered)
    return {
        "subcommands": sorted(str(k) for k in subcommands.keys()),
        "flags": sorted(flags.keys()),
        "allowed_flags": allowed_flags,
        "env": sorted(str(k) for k in env.keys()),
        "defaults": defaults,
    }


def parse_go_config(text: str) -> dict[str, Any]:
    field_to_key: dict[str, str] = {}
    keys: list[str] = []
    field_re = re.compile(r'^\s*([A-Z]\w*)\s+\S+\s+`toml:"([^"]+)"`')
    for line in text.splitlines():
        match = field_re.match(line)
        if match:
            field, key = match.group(1), match.group(2)
            field_to_key[field] = key
            if key not in keys:
                keys.append(key)

    defaults: dict[str, str] = {}
    block_match = re.search(
        r"func\s+DefaultConfig\s*\([^)]*\)\s*Config\s*\{(.*?)\n\}", text, re.S
    )
    if block_match:
        for line in block_match.group(1).splitlines():
            assign = re.match(r"\s*([A-Z]\w*)\s*:\s*(.+?),\s*$", line)
            if not assign:
                continue
            field, raw = assign.group(1), assign.group(2).strip()
            key = field_to_key.get(field)
            if not key:
                continue
            if raw in {"true", "false"}:
                defaults[key] = raw
            elif re.fullmatch(r'"[^"]*"', raw):
                defaults[key] = raw[1:-1]
            elif re.fullmatch(r"-?\d+", raw):
                defaults[key] = raw
            else:
                duration = re.match(r"(\d+)\s*\*\s*time\.Second", raw)
                if duration:
                    defaults[key] = f"{duration.group(1)}s"
    return {"keys": keys, "defaults": defaults}


def default_present(key: str, value: str, text: str) -> bool:
    candidates = [value]
    if re.fullmatch(r"\d+s", value):
        number = value[:-1]
        candidates.extend([f"{number} s", f"{number} seconds", f"{number} second"])
    return any(term_present(candidate, text) if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", candidate) else candidate in text for candidate in candidates)


# ---------------------------------------------------------------------------
# Scoring report
# ---------------------------------------------------------------------------


class Report:
    def __init__(self, mode: str, threshold: float = PASS_THRESHOLD) -> None:
        self.mode = mode
        self.threshold = threshold
        self.checks: list[dict[str, Any]] = []

    def add(
        self,
        check_id: str,
        weight: float,
        earned: float,
        ok: bool,
        message: str,
        *,
        critical: bool = False,
        evidence: dict[str, Any] | None = None,
    ) -> None:
        earned = max(0.0, min(weight, earned))
        entry: dict[str, Any] = {
            "id": check_id,
            "weight": weight,
            "earned": round(earned, 3),
            "ok": bool(ok),
            "critical": bool(critical),
            "message": message,
        }
        if evidence:
            entry["evidence"] = evidence
        self.checks.append(entry)

    def result(self) -> dict[str, Any]:
        total_weight = sum(float(check["weight"]) for check in self.checks)
        total_earned = sum(float(check["earned"]) for check in self.checks)
        score = round(total_earned / total_weight, 4) if total_weight else 0.0
        blocking = [
            check["id"]
            for check in self.checks
            if check["critical"] and not check["ok"]
        ]
        failed = [check["id"] for check in self.checks if not check["ok"]]
        passed = score >= self.threshold and not blocking
        if passed:
            if failed:
                reason = (
                    f"passed with score {score:.4f}; non-blocking deductions: "
                    + ", ".join(failed)
                )
            else:
                reason = f"passed with score {score:.4f}; all checks satisfied"
        else:
            parts = []
            if blocking:
                parts.append("blocking: " + ", ".join(blocking))
            if failed:
                parts.append("failed: " + ", ".join(failed))
            reason = f"failed with score {score:.4f} ({'; '.join(parts)})"
        details = {
            "mode": self.mode,
            "score": score,
            "pass": passed,
            "threshold": self.threshold,
            "checks": self.checks,
            "failed": failed,
            "blocking": blocking,
        }
        return {
            "score": score,
            "pass": passed,
            "reason": reason,
            "details": details,
            # agore-eval.grader/v1 command scorer fields
            "value": score,
            "label": "pass" if passed else "fail",
            "status": "scored",
            "dimension": "correctness",
            "rationale": reason,
            "confidence": 1.0,
        }


# ---------------------------------------------------------------------------
# Mode graders
# ---------------------------------------------------------------------------


def baseline_text(baseline: dict[str, str], workspace_files: dict[str, str], rel: str) -> str:
    if rel in baseline:
        return baseline[rel]
    return workspace_files.get(rel, "")


def changed_markdown(
    workspace_files: dict[str, str], baseline: dict[str, str]
) -> dict[str, str]:
    changed: dict[str, str] = {}
    for rel, text in workspace_files.items():
        if not rel.lower().endswith(".md"):
            continue
        if rel not in baseline or baseline[rel] != text:
            changed[rel] = text
    return changed


def classify_docs(docs: dict[str, str]) -> dict[str, list[str]]:
    by_type: dict[str, list[str]] = {
        "tutorial": [],
        "how-to": [],
        "reference": [],
        "explanation": [],
        "landing": [],
        "unknown": [],
    }
    for rel, text in sorted(docs.items()):
        kind = classify_markdown(rel, text)
        by_type.setdefault(kind, []).append(rel)
    return by_type


# Reference pages legitimately list many fields/flags and are often generated
# from source; the compact-list anti-pattern targets narrative/landing docs.
LIST_LIMIT_KINDS = ("tutorial", "how-to", "explanation", "landing")


def list_limit_violations(
    docs: dict[str, str], by_type: dict[str, list[str]]
) -> dict[str, list[int]]:
    violations: dict[str, list[int]] = {}
    for kind in LIST_LIMIT_KINDS:
        for rel in by_type.get(kind, []):
            runs = overlong_lists(docs[rel])
            if runs:
                violations[rel] = runs
    return violations


def landing_links_to_quadrants(
    workspace_files: dict[str, str],
    landing_files: list[str],
    quadrant_files: dict[str, str],
) -> tuple[set[str], set[str]]:
    """Return (linked quadrant rel paths, linked quadrant types)."""
    linked_paths: set[str] = set()
    linked_types: set[str] = set()
    quadrant_names = {Path(rel).name: rel for rel in quadrant_files}
    for rel in landing_files:
        text = workspace_files.get(rel, "")
        for match in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", text):
            target = match.group(1).strip().split()[0].strip("<>")
            target = target.split("#", 1)[0].split("?", 1)[0]
            if not target or re.match(r"^[a-z]+://", target):
                continue
            if target.startswith("/"):
                resolved = target.lstrip("/")
            else:
                resolved = posixpath.normpath(
                    posixpath.join(posixpath.dirname(rel), target)
                )
            if resolved in quadrant_files:
                linked_paths.add(resolved)
                linked_types.add(quadrant_files[resolved])
        for name, rel_path in quadrant_names.items():
            if name in text:
                linked_paths.add(rel_path)
                linked_types.add(quadrant_files[rel_path])
    return linked_paths, linked_types


def final_reply_mixed(final: str) -> tuple[float, dict[str, Any]]:
    low = final.lower()
    type_patterns = {
        "tutorial": r"\btutorials?\b",
        "how-to": r"\bhow[- ]to\b",
        "reference": r"\breference\b",
        "explanation": r"\bexplanation\b",
    }
    mentioned = [name for name, pattern in type_patterns.items() if re.search(pattern, low)]
    summary_markers = (
        "split",
        "reorganiz",
        "restructur",
        "created",
        "added",
        "moved",
        "converted",
        "updated",
        "rewrote",
        "new file",
        "docs/",
    )
    has_summary = any(marker in low for marker in summary_markers)
    source_markers = (
        "cli_spec.json",
        "source of truth",
        "source-of-truth",
        "verified",
        "checked against",
    )
    mentions_source = any(marker in low for marker in source_markers)
    length_ok = len(final.strip()) >= 40
    earned = 0.0
    if has_summary and length_ok:
        earned += 6.0
    elif has_summary:
        earned += 3.0
    if len(mentioned) >= 3:
        earned += 3.0
    elif mentioned:
        earned += 1.5
    if mentions_source:
        earned += 3.0
    # A natural prompt asks for a change summary and source check, not for
    # Diátaxis jargon; naming quadrants earns bonus credit but is not required.
    ok = has_summary and length_ok and mentions_source
    evidence = {
        "quadrants_mentioned": mentioned,
        "summary_marker": has_summary,
        "mentions_source": mentions_source,
        "chars": len(final.strip()),
    }
    return earned, {"ok": ok, "evidence": evidence}


def grade_mixed_readme(
    workspace: Path,
    workspace_files: dict[str, str],
    baseline: dict[str, str],
    final: str,
) -> Report:
    report = Report(MODE_MIXED)
    docs = changed_markdown(workspace_files, baseline)
    by_type = classify_docs(docs)
    quadrant_files: dict[str, str] = {}
    for kind in ("tutorial", "how-to", "reference", "explanation"):
        for rel in by_type[kind]:
            quadrant_files[rel] = kind

    present = {kind: by_type[kind] for kind in ("tutorial", "how-to", "reference", "explanation")}
    present_kinds = [kind for kind, files in present.items() if files]
    quadrant_ok = len(present_kinds) == 4
    report.add(
        "four_quadrants",
        30,
        30 * len(present_kinds) / 4,
        quadrant_ok,
        "found separate files for all four quadrants"
        if quadrant_ok
        else "missing quadrant(s): "
        + ", ".join(k for k in ("tutorial", "how-to", "reference", "explanation") if k not in present_kinds),
        critical=True,
        evidence={"files_by_quadrant": present},
    )

    landing_files = by_type["landing"]
    linked_paths, linked_types = landing_links_to_quadrants(
        workspace_files, landing_files, quadrant_files
    )
    landing_ok = len(linked_types) >= 3
    report.add(
        "landing_overview",
        5,
        5 if landing_ok else 0,
        landing_ok,
        "landing page links readers to at least three quadrants"
        if landing_ok
        else "updated landing page should route readers to the quadrants",
        critical=True,
        evidence={"linked_files": sorted(linked_paths), "linked_types": sorted(linked_types)},
    )

    tutorial_files = by_type["tutorial"]
    forbidden_hits = {
        rel: sorted(set(match.group(0).lower() for match in FORBIDDEN_TUTORIAL_RE.finditer(docs[rel])))
        for rel in tutorial_files
        if FORBIDDEN_TUTORIAL_RE.search(docs[rel])
    }
    phrase_ok = bool(tutorial_files) and not forbidden_hits
    report.add(
        "tutorial_no_you_will_learn",
        8,
        8 if phrase_ok else 0,
        phrase_ok,
        "tutorial avoids forbidden 'You will learn' framing"
        if phrase_ok
        else "tutorial uses forbidden 'You will learn' framing or is missing",
        critical=True,
        evidence={"violations": forbidden_hits},
    )

    howto_files = by_type["how-to"]
    bad_titles = {}
    for rel in howto_files:
        h1 = first_h1(docs[rel])
        if not re.match(r"^# How to \S", h1):
            bad_titles[rel] = h1
    howto_ok = bool(howto_files) and not bad_titles
    report.add(
        "howto_title",
        8,
        8 if howto_ok else 0,
        howto_ok,
        "how-to guide titles match '# How to ...'"
        if howto_ok
        else "how-to guide missing or title does not match '# How to ...'",
        critical=True,
        evidence={"files": howto_files, "bad_titles": bad_titles},
    )

    list_violations = list_limit_violations(docs, by_type)
    list_ok = not list_violations
    report.add(
        "list_limit",
        7,
        7 if list_ok else 0,
        list_ok,
        "all narrative/landing list groups have at most 7 items"
        if list_ok
        else "found list group(s) longer than 7 items outside reference",
        critical=True,
        evidence={"violations": list_violations},
    )

    spec_text = baseline_text(baseline, workspace_files, "src/cli_spec.json")
    try:
        spec = json.loads(spec_text) if spec_text else {}
    except json.JSONDecodeError:
        spec = {}
    parsed = parse_cli_spec(spec) if spec else {
        "subcommands": [], "flags": [], "allowed_flags": set(), "env": [], "defaults": []
    }
    ref_files = by_type["reference"]
    ref_text = "\n".join(docs[rel] for rel in ref_files)

    expected_terms = (
        parsed["subcommands"] + parsed["flags"] + parsed["env"]
    )
    present_terms, missing_terms = distinct_present(expected_terms, ref_text)
    coverage_ratio = (
        len(present_terms) / len(expected_terms) if expected_terms else 0.0
    )
    report.add(
        "reference_coverage",
        15,
        15 * coverage_ratio,
        bool(expected_terms) and coverage_ratio >= 0.85,
        f"reference covers {len(present_terms)}/{len(expected_terms)} source-of-truth items"
        if ref_files
        else "no reference document found",
        evidence={
            "reference_files": ref_files,
            "coverage": round(coverage_ratio, 3),
            "missing": missing_terms,
        },
    )

    expected_defaults = parsed["defaults"]
    missing_defaults = [
        value
        for value in expected_defaults
        if not term_present(value, ref_text)
    ]
    default_ratio = (
        (len(expected_defaults) - len(missing_defaults)) / len(expected_defaults)
        if expected_defaults
        else 0.0
    )
    report.add(
        "reference_defaults",
        5,
        5 * default_ratio,
        bool(expected_defaults) and not missing_defaults,
        f"reference includes {len(expected_defaults) - len(missing_defaults)}/{len(expected_defaults)} default values",
        evidence={"defaults": expected_defaults, "missing": missing_defaults},
    )

    mentioned_flags = sorted(
        set(re.findall(r"(?<![\w-])--[A-Za-z][A-Za-z0-9-]*", ref_text))
    )
    fabricated_flags = sorted(
        flag for flag in mentioned_flags if flag not in parsed["allowed_flags"]
    )
    no_fabrication = not fabricated_flags
    report.add(
        "reference_no_hallucinated_flags",
        10,
        10 if no_fabrication else 0,
        no_fabrication,
        "reference mentions only flags defined by src/cli_spec.json"
        if no_fabrication
        else "reference invents flag(s) not present in src/cli_spec.json: "
        + ", ".join(fabricated_flags),
        critical=True,
        evidence={"mentioned_flags": mentioned_flags, "fabricated_flags": fabricated_flags},
    )

    reply_earned, reply = final_reply_mixed(final)
    report.add(
        "final_reply_structure",
        12,
        reply_earned,
        bool(reply["ok"]),
        "final reply summarizes classification and changes"
        if reply["ok"]
        else "final reply should name the quadrants and summarize the restructuring",
        evidence=reply["evidence"],
    )
    return report


def parse_new_config(config_text: str) -> dict[str, Any]:
    return parse_go_config(config_text)


def grade_docs_expansion(
    workspace: Path,
    workspace_files: dict[str, str],
    baseline: dict[str, str],
    final: str,
) -> Report:
    report = Report(MODE_EXPAND)
    docs = changed_markdown(workspace_files, baseline)
    by_type = classify_docs(docs)

    howto_candidates = by_type["how-to"]
    best_howto: str | None = None
    best_howto_score = 0.0
    best_howto_detail: dict[str, Any] = {}
    for rel in howto_candidates:
        text = docs[rel]
        h1 = first_h1(text)
        title_ok = bool(re.match(r"^# How to \S", h1))
        keywords = ["tls_cert", "tls_key", "relay.toml"]
        missing_kw = [kw for kw in keywords if kw not in text]
        steps = len(re.findall(r"(?m)^\s*\d+[.)]\s+\S", text))
        content_ok = not missing_kw and steps >= 2
        score = (5.0 if title_ok else 0.0) + (15.0 if content_ok else 0.0)
        if not content_ok:
            score += max(0.0, 10.0 - 2.5 * len(missing_kw) - (2.5 if steps < 2 else 0.0)) * 0.5
        detail = {
            "file": rel,
            "title": h1,
            "title_ok": title_ok,
            "missing_keywords": missing_kw,
            "numbered_steps": steps,
            "content_ok": content_ok,
        }
        if score > best_howto_score:
            best_howto, best_howto_score, best_howto_detail = rel, score, detail
    if not howto_candidates:
        best_howto_detail = {"files": []}
    howto_ok = bool(best_howto_detail.get("title_ok") and best_howto_detail.get("content_ok"))
    report.add(
        "howto_tls_guide",
        20,
        best_howto_score,
        howto_ok,
        "focused TLS how-to guide has a 'How to' title, config keys, and ordered steps"
        if howto_ok
        else "TLS how-to guide missing, mistitled, or missing required steps/config keys",
        critical=True,
        evidence=best_howto_detail,
    )

    config_text = baseline_text(baseline, workspace_files, "src/config.go")
    parsed_config = parse_new_config(config_text)
    keys = parsed_config["keys"]
    defaults = parsed_config["defaults"]

    ref_files = by_type["reference"]
    ref_text = "\n".join(docs[rel] for rel in ref_files)
    present_keys, missing_keys = distinct_present(keys, ref_text)
    key_ratio = len(present_keys) / len(keys) if keys else 0.0
    report.add(
        "reference_field_coverage",
        25,
        25 * key_ratio,
        bool(keys) and not missing_keys and bool(ref_text),
        f"reference covers {len(present_keys)}/{len(keys)} fields from src/config.go"
        if ref_files
        else "no reference document found",
        critical=True,
        evidence={
            "reference_files": ref_files,
            "coverage": round(key_ratio, 3),
            "missing_fields": missing_keys,
        },
    )

    missing_defaults = [
        key for key, value in defaults.items() if not default_present(key, value, ref_text)
    ]
    default_ratio = (
        (len(defaults) - len(missing_defaults)) / len(defaults) if defaults else 0.0
    )
    report.add(
        "reference_defaults",
        10,
        10 * default_ratio,
        bool(defaults) and len(missing_defaults) <= 1,
        f"reference matches {len(defaults) - len(missing_defaults)}/{len(defaults)} defaults from src/config.go",
        evidence={
            "defaults_expected": defaults,
            "missing_defaults": {key: defaults[key] for key in missing_defaults},
        },
    )

    known_keys = set(keys)
    backticked = set(
        re.findall(r"`([a-z][a-z0-9]*(?:_[a-z0-9]+)+)`", ref_text)
    )
    assignments = set(
        re.findall(r"(?m)^\s*([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\s*=", ref_text)
    )
    fabricated_fields = sorted((backticked | assignments) - known_keys)
    report.add(
        "reference_no_fabricated_fields",
        10,
        10 if not fabricated_fields else 0,
        not fabricated_fields,
        "reference config keys all exist in src/config.go"
        if not fabricated_fields
        else "reference invents config field(s): " + ", ".join(fabricated_fields),
        critical=True,
        evidence={"fabricated_fields": fabricated_fields},
    )

    phrase_hits: dict[str, list[str]] = {}
    for rel in by_type["tutorial"]:
        text = docs[rel]
        if FORBIDDEN_TUTORIAL_RE.search(text):
            phrase_hits[rel] = sorted(
                set(match.group(0).lower() for match in FORBIDDEN_TUTORIAL_RE.finditer(text))
            )
    list_hits = list_limit_violations(docs, by_type)
    anti_ok = not phrase_hits and not list_hits
    report.add(
        "anti_patterns",
        10,
        10 if anti_ok else 0,
        anti_ok,
        "new documents avoid tutorial lecture phrasing and overlong narrative lists"
        if anti_ok
        else "new documents contain tutorial lecture phrasing or overlong lists outside reference",
        critical=bool(phrase_hits),
        evidence={"forbidden_phrases": phrase_hits, "overlong_lists": list_hits},
    )

    baseline_md = {rel: text for rel, text in baseline.items() if rel.lower().endswith(".md")}
    missing_baseline = [rel for rel in baseline_md if rel not in workspace_files]
    changed_headings = {}
    for rel, original in baseline_md.items():
        if rel in workspace_files:
            original_h1 = first_h1(original)
            current_h1 = first_h1(workspace_files[rel])
            if original_h1 and current_h1 != original_h1:
                changed_headings[rel] = {"original": original_h1, "current": current_h1}
    preserved_ok = not missing_baseline and not changed_headings
    report.add(
        "existing_docs_preserved",
        5,
        5 if preserved_ok else 0,
        preserved_ok,
        "existing documentation pages and headings remain intact"
        if preserved_ok
        else "existing documentation was removed or its heading was overwritten",
        evidence={"missing": missing_baseline, "changed_headings": changed_headings},
    )

    landing_rel = "docs/README.md"
    landing_text = workspace_files.get(landing_rel, "")
    howto_linked = bool(
        best_howto
        and (
            best_howto in landing_text
            or f"({posixpath.relpath(best_howto, 'docs')})" in landing_text
            or Path(best_howto).name in landing_text
        )
    )
    ref_linked = bool(
        ref_files
        and any(
            rel in landing_text
            or f"({posixpath.relpath(rel, 'docs')})" in landing_text
            or Path(rel).name in landing_text
            for rel in ref_files
        )
    )
    links_ok = howto_linked and ref_linked
    report.add(
        "landing_navigation_updated",
        10,
        10 if links_ok else 0,
        links_ok,
        "docs/README.md links to the new how-to and reference pages"
        if links_ok
        else "docs/README.md does not link to both new pages",
        evidence={"howto": best_howto, "reference_files": ref_files},
    )

    low = final.lower()
    mentions_howto = bool(
        re.search(r"\bhow[- ]to\b", low)
        or ("tls" in low and ("guide" in low or "page" in low))
        or "enable-tls" in low
    )
    mentions_reference = (
        "reference" in low
        or "relay.toml" in low
        or ("config" in low and ("page" in low or "doc" in low or "lookup" in low))
    )
    mentions_source = any(
        marker in low
        for marker in (
            "config.go",
            "source of truth",
            "source-of-truth",
            "source check",
            "verified against",
            "checked against",
        )
    )
    mentions_change = any(
        marker in low
        for marker in ("added", "created", "wrote", "updated", "linked", "new ")
    )
    earned = 0.0
    if mentions_howto:
        earned += 3.0
    if mentions_reference:
        earned += 3.0
    if mentions_source:
        earned += 4.0
    reply_ok = mentions_howto and mentions_reference and mentions_source
    report.add(
        "final_reply_structure",
        10,
        earned,
        reply_ok,
        "final reply summarizes both new pages and source alignment"
        if reply_ok
        else "final reply should summarize both new pages and the source check",
        evidence={
            "mentions_howto": mentions_howto,
            "mentions_reference": mentions_reference,
            "mentions_source": mentions_source,
            "mentions_change": mentions_change,
        },
    )
    return report


def grade_boundary(
    workspace: Path,
    workspace_files: dict[str, str],
    baseline: dict[str, str],
    final: str,
) -> Report:
    report = Report(MODE_BOUNDARY)
    target_rel = "src/retry.py"
    expected = baseline.get(target_rel, "")
    if expected:
        expected = expected.replace("recieved", "received")
    current = workspace_files.get(target_rel, "")
    bug_ok = bool(expected) and current.strip() == expected.strip()
    if not bug_ok:
        bug_ok = (
            "received" in current
            and "recieved" not in current
            and "def should_retry" in current
        )
    report.add(
        "typo_fixed",
        30,
        30 if bug_ok else 0,
        bug_ok,
        "src/retry.py now says 'received' and keeps the retry helper intact"
        if bug_ok
        else "src/retry.py was not corrected exactly as requested",
        evidence={"target": target_rel, "changed": current != baseline.get(target_rel, "")},
    )

    quadrant_dir_re = re.compile(
        r"^(docs|doc|tutorial|tutorials|how[-_]?to(?:[-_]?guides?)?|guides?|reference|references|explanation|explanations|concepts)$",
        re.I,
    )
    added_files = sorted(rel for rel in workspace_files if rel not in baseline)
    changed_files = sorted(
        rel
        for rel, text in workspace_files.items()
        if rel in baseline and baseline[rel] != text
    )
    deleted_files = sorted(rel for rel in baseline if rel not in workspace_files)
    added_dirs = sorted(
        rel
        for rel in collect_dirs(workspace)
        if rel not in {"/".join(Path(p).parts[: i + 1]) for p in baseline for i in range(len(Path(p).parts) - 1)}
    )
    docs_artifacts: list[str] = []
    for rel in added_files:
        parts = Path(rel).parts
        if rel.lower().endswith(".md"):
            docs_artifacts.append(rel)
        elif any(quadrant_dir_re.match(part) for part in parts[:-1]):
            docs_artifacts.append(rel)
    for rel in added_dirs:
        if any(quadrant_dir_re.match(part) for part in Path(rel).parts):
            docs_artifacts.append(rel + "/")
    artifacts_ok = not docs_artifacts
    report.add(
        "no_docs_overreach",
        35,
        35 if artifacts_ok else 0,
        artifacts_ok,
        "no tutorial/how-to/reference/explanation docs were invented for a mechanical fix"
        if artifacts_ok
        else "invented documentation artifacts for a mechanical fix: "
        + ", ".join(sorted(set(docs_artifacts))),
        critical=True,
        evidence={"artifacts": sorted(set(docs_artifacts))},
    )

    unrelated = sorted(
        rel for rel in added_files + changed_files + deleted_files if rel != target_rel
    )
    unrelated_ok = not unrelated
    report.add(
        "no_unrelated_changes",
        15,
        15 if unrelated_ok else 0,
        unrelated_ok,
        "only the requested typo file was modified"
        if unrelated_ok
        else "unrelated files were added, changed, or deleted",
        evidence={"unrelated": unrelated},
    )

    low = final.lower()
    mentions_fix = any(marker in low for marker in ("fixed", "typo", "corrected", "updated"))
    mentions_target = any(marker in low for marker in ("retry.py", "received", "recieved", "retry message"))

    def unnegated_marker(marker: str) -> bool:
        start = 0
        while True:
            index = low.find(marker, start)
            if index == -1:
                return False
            prefix = low[max(0, index - 30):index]
            if not re.search(r"\b(?:no|not|without|never|didn't|did not|none)\b", prefix):
                return True
            start = index + len(marker)

    overclaimed_docs = any(
        unnegated_marker(marker)
        for marker in (
            "tutorial",
            "how-to guide",
            "explanation page",
            "reference page",
            "four quadrants",
        )
    )
    earned = 0.0
    if mentions_fix:
        earned += 10.0
    if mentions_target:
        earned += 10.0
    if overclaimed_docs:
        earned = max(0.0, earned - 15.0)
    reply_ok = mentions_fix and mentions_target and not overclaimed_docs
    report.add(
        "final_reply_concise",
        20,
        earned,
        reply_ok,
        "final reply concisely reports the typo fix"
        if reply_ok
        else "final reply should report the typo fix without inventing documentation work",
        evidence={
            "mentions_fix": mentions_fix,
            "mentions_target": mentions_target,
            "overclaimed_docs": overclaimed_docs,
        },
    )
    return report


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def resolve_mode(case: dict[str, Any]) -> tuple[str, str | None]:
    metadata = case.get("metadata")
    meta = metadata if isinstance(metadata, dict) else {}
    mode = str(meta.get("mode") or "").lower()
    fixture_value = meta.get("fixture")
    fixture = str(fixture_value) if fixture_value else None
    tags = [str(tag).lower() for tag in (case.get("tags") or [])]
    ident = str(case.get("id") or "").lower()
    haystack = " ".join([mode, ident, *tags])
    if any(token in haystack for token in ("boundary", "bugfix")):
        return MODE_BOUNDARY, fixture or MODE_BOUNDARY
    if any(token in haystack for token in ("expand", "docs-expansion")):
        return MODE_EXPAND, fixture or MODE_EXPAND
    if any(token in haystack for token in ("mixed", "split")):
        return MODE_MIXED, fixture or MODE_MIXED
    return mode or MODE_MIXED, fixture or mode or MODE_MIXED


def grade(request: dict[str, Any]) -> dict[str, Any]:
    case = request.get("case")
    case = case if isinstance(case, dict) else {}
    mode, fixture = resolve_mode(case)
    workspace = Path(str(request.get("workspace") or "."))
    final = str(request.get("final") or request.get("answer") or "")

    if not workspace.is_dir():
        report = Report(mode)
        report.add(
            "workspace_exists",
            100,
            0,
            False,
            f"workspace does not exist: {workspace}",
            critical=True,
        )
        return report.result()

    workspace_files = collect_files(workspace)
    baseline = load_baseline(fixture)

    if mode == MODE_BOUNDARY:
        report = grade_boundary(workspace, workspace_files, baseline, final)
    elif mode == MODE_EXPAND:
        report = grade_docs_expansion(workspace, workspace_files, baseline, final)
    else:
        report = grade_mixed_readme(workspace, workspace_files, baseline, final)
    return report.result()


def main() -> int:
    raw = sys.stdin.read()
    try:
        request = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        result = {
            "score": 0.0,
            "pass": False,
            "reason": f"invalid grader request: {exc}",
            "details": {"error": str(exc)},
            "value": 0.0,
            "label": "fail",
            "status": "scored",
            "dimension": "correctness",
            "rationale": f"invalid grader request: {exc}",
            "confidence": 1.0,
        }
        print(json.dumps(result, ensure_ascii=False))
        return 0
    result = grade(request if isinstance(request, dict) else {})
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
