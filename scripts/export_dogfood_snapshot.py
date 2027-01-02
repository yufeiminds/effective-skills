#!/usr/bin/env python3
"""Export a sanitized dogfood snapshot for agore.dev.

The snapshot conforms to ``agore.dev/lib/dogfood-schema.ts``
(``schemaVersion: "1.0"``). It is built offline from:

* ``agore skill inspect --format json`` output,
* ``agore skill lint --format json`` output,
* one or more ``agore-eval`` ``summary.json`` files
  (``schema: agore-eval.summary/v1``).

Only repository metadata, token budgets, lint counts, and aggregate evaluation
metrics are emitted; no prompts, trajectories, secrets, or raw API responses
are included.

For each A/B comparison matrix, ``avgCostUsd`` is the mean per-result cost across
the baseline and with-skill cells, and ``avgLatencyMs`` is the mean per-result
latency across the two cells.
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SUMMARY_SCHEMA = "agore-eval.summary/v1"
SNAPSHOT_SCHEMA = "1.0"
DEFAULT_REPO = "https://github.com/yufeiminds/effective-skills"


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc


def number(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool) or value is None:
        return default
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(result) or math.isinf(result):
        return default
    return result


def clamp(value: Any, low: float, high: float) -> float:
    result = number(value, low)
    return max(low, min(high, result))


def nonnegative(value: Any) -> float:
    return max(0.0, number(value, 0.0))


def nonnegative_int(value: Any) -> int:
    return max(0, int(round(nonnegative(value))))


def validate_url(value: str, field: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"{field} must be an http(s) URL, got {value!r}")
    return value


def normalize_timestamp(raw: str | None) -> str:
    if not raw:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        return now.isoformat().replace("+00:00", "Z")
    text = raw.strip()
    if text.endswith("Z"):
        candidate = text[:-1] + "+00:00"
    else:
        candidate = text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise ValueError(f"--generated-at is not RFC 3339: {raw!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    parsed = parsed.astimezone(timezone.utc).replace(microsecond=0)
    return parsed.isoformat().replace("+00:00", "Z")


def default_commit(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(root),
            text=True,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(
            "--commit is required when git HEAD cannot be resolved"
        ) from exc
    commit = proc.stdout.strip()
    if len(commit) < 7:
        raise ValueError(f"resolved commit is too short: {commit!r}")
    return commit


def default_repo() -> str:
    server = os.environ.get("GITHUB_SERVER_URL", "").strip()
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if server and repository:
        return f"{server.rstrip('/')}/{repository}"
    return DEFAULT_REPO


def parse_frontmatter_version(skill_md: Path) -> str | None:
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        return None
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end is None:
        return None
    frontmatter = lines[1:end]
    top_version: str | None = None
    metadata_version: str | None = None
    in_metadata = False
    metadata_indent = 0
    for line in frontmatter:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if indent == 0:
            in_metadata = False
            if stripped.startswith("metadata:"):
                in_metadata = True
                metadata_indent = indent
                continue
            match = re.match(r"^version:\s*(.+)$", stripped)
            if match:
                top_version = clean_scalar(match.group(1))
            continue
        if in_metadata and indent > metadata_indent:
            match = re.match(r"^version:\s*(.+)$", stripped)
            if match:
                metadata_version = clean_scalar(match.group(1))
    return metadata_version or top_version


def clean_scalar(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return value.strip()


def normalize_posix(value: Any) -> str:
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text.rstrip("/")


def load_inspect_reports(path: Path) -> list[dict[str, Any]]:
    data = read_json(path)
    if isinstance(data, dict):
        for key in ("skills", "reports", "items"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array of inspect reports")
    reports: list[dict[str, Any]] = []
    for item in data:
        if isinstance(item, dict):
            reports.append(item)
    return reports


def load_lint_diagnostics(path: Path) -> list[dict[str, Any]]:
    data = read_json(path)
    if isinstance(data, dict):
        for key in ("diagnostics", "issues", "items"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array of lint diagnostics")
    return [item for item in data if isinstance(item, dict)]


def build_skills(
    inspect_reports: list[dict[str, Any]],
    diagnostics: list[dict[str, Any]],
    root: Path,
) -> list[dict[str, Any]]:
    skills: list[dict[str, Any]] = []
    for report in inspect_reports:
        skill_dir = normalize_posix(report.get("skill_dir") or report.get("path"))
        name = str(
            report.get("skill_name")
            or report.get("name")
            or skill_dir.rsplit("/", 1)[-1]
        ).strip()
        if not name:
            raise ValueError("inspect report is missing skill_name")
        if not skill_dir:
            skill_dir = f"skills/{name}"
        version = parse_frontmatter_version(root / skill_dir / "SKILL.md")
        if not version:
            version = str(report.get("latest_version") or "").strip() or "0.0.0"
        files = report.get("files")
        if not isinstance(files, list):
            files = []
        l3_files = sum(
            1
            for entry in files
            if isinstance(entry, dict) and entry.get("exists", True) is not False
        )
        errors = 0
        warnings = 0
        for diag in diagnostics:
            diag_skill = str(diag.get("skill_name") or diag.get("skill") or "").strip()
            diag_dir = normalize_posix(diag.get("skill_dir"))
            if diag_skill == name or (diag_dir and diag_dir == skill_dir):
                severity = str(diag.get("severity") or "").strip().lower()
                if severity == "error":
                    errors += 1
                elif severity == "warning":
                    warnings += 1
        skills.append(
            {
                "name": name,
                "path": skill_dir,
                "version": version,
                "budget": {
                    "l1Tokens": nonnegative_int(report.get("l1_tokens", 0)),
                    "l2Tokens": nonnegative_int(report.get("l2_tokens", 0)),
                    "l3Tokens": nonnegative_int(report.get("l3_total_tokens", 0)),
                    "l3Files": nonnegative_int(l3_files),
                },
                "lint": {
                    "errors": errors,
                    "warnings": warnings,
                    "strictPassed": errors == 0 and warnings == 0,
                },
            }
        )
    skills.sort(key=lambda item: (item["path"], item["name"]))
    return skills


def cell_key(cell: Any) -> tuple[str, str, str, str, str]:
    cell = cell if isinstance(cell, dict) else {}
    skill = str(cell.get("skill") or "none").strip() or "none"
    mcp = str(cell.get("mcp") or "none").strip() or "none"
    return (
        normalize_posix(cell.get("agent")),
        normalize_posix(cell.get("model")),
        skill,
        mcp,
        normalize_posix(cell.get("benchmark")),
    )


def cell_lookup(summary: dict[str, Any]) -> dict[tuple[str, str, str, str, str], dict[str, Any]]:
    lookup: dict[tuple[str, str, str, str, str], dict[str, Any]] = {}
    cells = summary.get("cells")
    if isinstance(cells, list):
        for entry in cells:
            if isinstance(entry, dict):
                lookup[cell_key(entry.get("cell"))] = entry
    return lookup


def comparisons_from_summary(summary: dict[str, Any]) -> list[dict[str, Any]]:
    raw = summary.get("comparisons")
    if isinstance(raw, list) and raw:
        return [item for item in raw if isinstance(item, dict)]
    # Fallback for summaries produced without the comparisons block: pair
    # skill=none baselines with skill-enabled candidates sharing agent/model/mcp.
    cells = summary.get("cells")
    if not isinstance(cells, list):
        return []
    baselines: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for entry in cells:
        if not isinstance(entry, dict):
            continue
        cell = entry.get("cell") if isinstance(entry.get("cell"), dict) else {}
        skill = str(cell.get("skill") or "none").strip() or "none"
        if skill != "none":
            continue
        key = (
            normalize_posix(cell.get("agent")),
            normalize_posix(cell.get("model")),
            normalize_posix(cell.get("mcp")),
            normalize_posix(cell.get("benchmark")),
        )
        baselines.setdefault(key, entry)
    produced: list[dict[str, Any]] = []
    for entry in cells:
        if not isinstance(entry, dict):
            continue
        cell = entry.get("cell") if isinstance(entry.get("cell"), dict) else {}
        skill = str(cell.get("skill") or "none").strip() or "none"
        if skill == "none":
            continue
        key = (
            normalize_posix(cell.get("agent")),
            normalize_posix(cell.get("model")),
            normalize_posix(cell.get("mcp")),
            normalize_posix(cell.get("benchmark")),
        )
        base = baselines.get(key)
        if base is None:
            continue
        base_cell = base.get("cell", {})
        base_totals = base.get("totals", {}) if isinstance(base.get("totals"), dict) else {}
        cand_totals = entry.get("totals", {}) if isinstance(entry.get("totals"), dict) else {}
        produced.append(
            {
                "skill": skill,
                "baseline_cell": base_cell,
                "candidate_cell": cell,
                "baseline_pass_rate": base_totals.get("pass_rate", 0),
                "candidate_pass_rate": cand_totals.get("pass_rate", 0),
                "delta_pass_rate": number(cand_totals.get("pass_rate"))
                - number(base_totals.get("pass_rate")),
                "baseline_cost_usd": base_totals.get("cost_usd", 0),
                "candidate_cost_usd": cand_totals.get("cost_usd", 0),
                "baseline_latency_ms": base_totals.get("latency_ms", 0),
                "candidate_latency_ms": cand_totals.get("latency_ms", 0),
            }
        )
    return produced


def build_matrix(
    summary: dict[str, Any],
    comparison: dict[str, Any],
    report_url: str | None,
) -> dict[str, Any] | None:
    run = summary.get("run") if isinstance(summary.get("run"), dict) else {}
    lookup = cell_lookup(summary)
    baseline_cell = comparison.get("baseline_cell")
    candidate_cell = comparison.get("candidate_cell")
    baseline_cell = baseline_cell if isinstance(baseline_cell, dict) else {}
    candidate_cell = candidate_cell if isinstance(candidate_cell, dict) else {}

    skill = str(
        comparison.get("skill") or candidate_cell.get("skill") or ""
    ).strip()
    if not skill or skill == "none":
        return None
    benchmark = str(
        candidate_cell.get("benchmark")
        or baseline_cell.get("benchmark")
        or run.get("benchmark")
        or run.get("evaluation")
        or ""
    ).strip()
    if not benchmark:
        raise ValueError(f"cannot determine benchmark for skill {skill!r}")
    model = str(
        candidate_cell.get("model") or baseline_cell.get("model") or ""
    ).strip()
    if not model:
        raise ValueError(f"cannot determine model for skill {skill!r}")

    baseline_entry = lookup.get(cell_key(baseline_cell), {})
    candidate_entry = lookup.get(cell_key(candidate_cell), {})
    baseline_totals = (
        baseline_entry.get("totals")
        if isinstance(baseline_entry.get("totals"), dict)
        else {}
    )
    candidate_totals = (
        candidate_entry.get("totals")
        if isinstance(candidate_entry.get("totals"), dict)
        else {}
    )

    trials = nonnegative_int(run.get("trials", 1)) or 1
    candidate_results = nonnegative_int(candidate_totals.get("results", 0))
    baseline_results = nonnegative_int(baseline_totals.get("results", 0))
    cases = nonnegative_int(round(candidate_results / trials)) if trials else 0

    baseline_rate = clamp(
        comparison.get("baseline_pass_rate", baseline_totals.get("pass_rate", 0)),
        0.0,
        1.0,
    )
    with_skill_rate = clamp(
        comparison.get("candidate_pass_rate", candidate_totals.get("pass_rate", 0)),
        0.0,
        1.0,
    )
    if "delta_pass_rate" in comparison:
        delta = clamp(comparison.get("delta_pass_rate"), -1.0, 1.0)
    else:
        delta = clamp(with_skill_rate - baseline_rate, -1.0, 1.0)

    candidate_cost = nonnegative(
        candidate_totals.get("cost_usd", comparison.get("candidate_cost_usd", 0))
    )
    baseline_cost = nonnegative(
        baseline_totals.get("cost_usd", comparison.get("baseline_cost_usd", 0))
    )
    cost_averages: list[float] = []
    if candidate_results > 0:
        cost_averages.append(candidate_cost / candidate_results)
    if baseline_results > 0:
        cost_averages.append(baseline_cost / baseline_results)
    avg_cost = sum(cost_averages) / len(cost_averages) if cost_averages else 0.0

    candidate_latency = nonnegative(
        candidate_totals.get(
            "latency_ms", comparison.get("candidate_latency_ms", 0)
        )
    )
    baseline_latency = nonnegative(
        baseline_totals.get("latency_ms", comparison.get("baseline_latency_ms", 0))
    )
    latency_values: list[float] = []
    if candidate_totals or "candidate_latency_ms" in comparison:
        latency_values.append(candidate_latency)
    if baseline_totals or "baseline_latency_ms" in comparison:
        latency_values.append(baseline_latency)
    avg_latency = (
        sum(latency_values) / len(latency_values) if latency_values else 0.0
    )

    matrix: dict[str, Any] = {
        "skill": skill,
        "benchmark": benchmark,
        "model": model,
        "cases": cases,
        "trials": trials,
        "baselinePassRate": round(baseline_rate, 6),
        "withSkillPassRate": round(with_skill_rate, 6),
        "deltaPassRate": round(delta, 6),
        "avgCostUsd": round(avg_cost, 6),
        "avgLatencyMs": round(avg_latency, 2),
    }
    if report_url:
        matrix["reportUrl"] = report_url
    return matrix


def expand_summary_paths(raw_paths: list[str]) -> list[Path]:
    paths: list[Path] = []
    for raw in raw_paths:
        matches = sorted(glob.glob(raw))
        if not matches:
            matches = [raw]
        for match in matches:
            path = Path(match)
            if path.is_dir():
                candidate = path / "summary.json"
                if candidate.is_file():
                    paths.append(candidate)
                else:
                    paths.extend(sorted(path.rglob("summary.json")))
            else:
                paths.append(path)
    seen: set[Path] = set()
    unique: list[Path] = []
    for path in paths:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            unique.append(path)
    return unique


def build_snapshot(
    *,
    inspect_reports: list[dict[str, Any]],
    diagnostics: list[dict[str, Any]],
    summaries: list[tuple[Path, dict[str, Any]]],
    root: Path,
    repo: str,
    commit: str,
    tag: str | None,
    generated_at: str,
    report_url: str | None,
) -> dict[str, Any]:
    if len(commit) < 7:
        raise ValueError("commit must be at least 7 characters")
    repo = validate_url(repo, "repo")
    if report_url:
        report_url = validate_url(report_url, "reportUrl")
    skills = build_skills(inspect_reports, diagnostics, root)
    matrices: list[dict[str, Any]] = []
    for path, summary in summaries:
        if not isinstance(summary, dict):
            raise ValueError(f"{path} must contain a JSON object")
        if summary.get("schema") != SUMMARY_SCHEMA:
            raise ValueError(
                f"{path} has schema {summary.get('schema')!r}; expected {SUMMARY_SCHEMA!r}"
            )
        summary_report_url = report_url
        if not summary_report_url and isinstance(summary.get("report_url"), str):
            summary_report_url = validate_url(summary["report_url"], "reportUrl")
        for comparison in comparisons_from_summary(summary):
            matrix = build_matrix(summary, comparison, summary_report_url)
            if matrix is not None:
                matrices.append(matrix)
    matrices.sort(
        key=lambda item: (
            item["skill"],
            item["benchmark"],
            item["model"],
            item["withSkillPassRate"],
        )
    )
    snapshot: dict[str, Any] = {
        "schemaVersion": SNAPSHOT_SCHEMA,
        "repo": repo,
        "commit": commit,
    }
    if tag:
        snapshot["tag"] = tag
    snapshot["generatedAt"] = generated_at
    snapshot["skills"] = skills
    snapshot["evalMatrices"] = matrices
    validate_snapshot(snapshot)
    return snapshot


def validate_snapshot(snapshot: dict[str, Any]) -> None:
    if snapshot.get("schemaVersion") != SNAPSHOT_SCHEMA:
        raise ValueError("snapshot schemaVersion must be '1.0'")
    validate_url(str(snapshot.get("repo", "")), "repo")
    if len(str(snapshot.get("commit", ""))) < 7:
        raise ValueError("snapshot commit must be at least 7 characters")
    generated = str(snapshot.get("generatedAt", ""))
    if not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$", generated):
        raise ValueError("snapshot generatedAt must be RFC 3339 UTC")
    for skill in snapshot.get("skills", []):
        for key in ("l1Tokens", "l2Tokens", "l3Tokens", "l3Files"):
            if not isinstance(skill["budget"].get(key), int) or skill["budget"][key] < 0:
                raise ValueError(f"invalid budget.{key} for {skill.get('name')}")
        for key in ("errors", "warnings"):
            if not isinstance(skill["lint"].get(key), int) or skill["lint"][key] < 0:
                raise ValueError(f"invalid lint.{key} for {skill.get('name')}")
    for matrix in snapshot.get("evalMatrices", []):
        for key in ("baselinePassRate", "withSkillPassRate"):
            value = matrix.get(key)
            if not isinstance(value, (int, float)) or not (0 <= value <= 1):
                raise ValueError(f"{key} out of [0,1]")
        delta = matrix.get("deltaPassRate")
        if not isinstance(delta, (int, float)) or not (-1 <= delta <= 1):
            raise ValueError("deltaPassRate out of [-1,1]")
        for key in ("avgCostUsd", "avgLatencyMs"):
            value = matrix.get(key)
            if not isinstance(value, (int, float)) or value < 0:
                raise ValueError(f"{key} must be nonnegative")
        for key in ("cases", "trials"):
            value = matrix.get(key)
            if not isinstance(value, int) or value < 0:
                raise ValueError(f"{key} must be a nonnegative integer")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Export a sanitized agore.dev dogfood snapshot (schema 1.0)."
    )
    parser.add_argument(
        "--inspect",
        required=True,
        help="path to `agore skill inspect --format json` output",
    )
    parser.add_argument(
        "--lint",
        required=True,
        help="path to `agore skill lint --format json` output",
    )
    parser.add_argument(
        "--summary",
        action="append",
        required=True,
        help="path/glob to an agore-eval summary.json (repeatable)",
    )
    parser.add_argument("--output", required=True, help="snapshot JSON output path")
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    parser.add_argument("--repo", default=None, help="repository URL")
    parser.add_argument("--commit", default=None, help="commit SHA (7+ chars)")
    parser.add_argument("--tag", default=None, help="optional git tag")
    parser.add_argument(
        "--report-url",
        default=None,
        help="optional CI run/report URL attached as evalMatrices[].reportUrl",
    )
    parser.add_argument(
        "--generated-at",
        default=None,
        help="optional RFC 3339 UTC timestamp (default: now)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.root).resolve()
    try:
        inspect_path = Path(args.inspect)
        lint_path = Path(args.lint)
        inspect_reports = load_inspect_reports(inspect_path)
        diagnostics = load_lint_diagnostics(lint_path)
        summary_paths = expand_summary_paths(args.summary)
        if not summary_paths:
            raise ValueError("no summary.json files found")
        summaries: list[tuple[Path, dict[str, Any]]] = []
        for path in summary_paths:
            summaries.append((path, read_json(path)))
        commit = args.commit or default_commit(root)
        repo = args.repo or default_repo()
        snapshot = build_snapshot(
            inspect_reports=inspect_reports,
            diagnostics=diagnostics,
            summaries=summaries,
            root=root,
            repo=repo,
            commit=commit,
            tag=args.tag,
            generated_at=normalize_timestamp(args.generated_at),
            report_url=args.report_url,
        )
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
