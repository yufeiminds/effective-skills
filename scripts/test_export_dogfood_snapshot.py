#!/usr/bin/env python3
"""Unit tests for the dogfood snapshot exporter."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import export_dogfood_snapshot as exporter  # noqa: E402

SCRIPT_PATH = SCRIPT_DIR / "export_dogfood_snapshot.py"


def inspect_report(
    name: str,
    path: str,
    l1: int,
    l2: int,
    l3: int,
    files: list[dict],
) -> dict:
    return {
        "skill_name": name,
        "skill_dir": path,
        "l1_tokens": l1,
        "l2_tokens": l2,
        "l3_total_tokens": l3,
        "files": files,
    }


def make_cells(
    *,
    benchmark: str = "clean-code-skill-v1",
    model: str = "glm-4.7-flash",
    baseline_pass: float = 0.333333,
    with_skill_pass: float = 1.0,
    baseline_results: int = 3,
    candidate_results: int = 3,
    baseline_cost: float = 0.03,
    candidate_cost: float = 0.06,
    baseline_latency: int = 1200,
    candidate_latency: int = 2400,
) -> tuple[list[dict], list[dict], dict]:
    base_cell = {
        "agent": "solver",
        "model": model,
        "skill": "none",
        "mcp": "none",
        "benchmark": benchmark,
    }
    cand_cell = {
        "agent": "solver",
        "model": model,
        "skill": "clean-code",
        "mcp": "none",
        "benchmark": benchmark,
    }
    cells = [
        {
            "cell": base_cell,
            "totals": {
                "results": baseline_results,
                "passed": 1,
                "failed": baseline_results - 1,
                "pass_rate": baseline_pass,
                "cost_usd": baseline_cost,
                "latency_ms": baseline_latency,
            },
        },
        {
            "cell": cand_cell,
            "totals": {
                "results": candidate_results,
                "passed": candidate_results,
                "failed": 0,
                "pass_rate": with_skill_pass,
                "cost_usd": candidate_cost,
                "latency_ms": candidate_latency,
            },
        },
    ]
    comparison = {
        "skill": "clean-code",
        "baseline_cell": base_cell,
        "candidate_cell": cand_cell,
        "baseline_pass_rate": baseline_pass,
        "candidate_pass_rate": with_skill_pass,
        "delta_pass_rate": with_skill_pass - baseline_pass,
        "baseline_cost_usd": baseline_cost,
        "candidate_cost_usd": candidate_cost,
        "baseline_latency_ms": baseline_latency,
        "candidate_latency_ms": candidate_latency,
    }
    summary = {
        "schema": "agore-eval.summary/v1",
        "run": {
            "id": "run_test",
            "evaluation": "clean-code-glm-ab",
            "trials": 1,
            "cells": [base_cell, cand_cell],
        },
        "generated_at": "2026-12-29T20:05:00Z",
        "cells": cells,
        "comparisons": [comparison],
    }
    return cells, [comparison], summary


def write_skill(root: Path, path: str, name: str, version: str | None) -> None:
    skill_dir = root / path
    skill_dir.mkdir(parents=True, exist_ok=True)
    if version is None:
        frontmatter = f"---\nname: {name}\ndescription: demo\n---\n\n# {name}\n"
    else:
        frontmatter = (
            f"---\nname: {name}\ndescription: demo\nmetadata:\n"
            f"  author: tester\n  version: \"{version}\"\n---\n\n# {name}\n"
        )
    (skill_dir / "SKILL.md").write_text(frontmatter, encoding="utf-8")


class BuildSnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        write_skill(self.root, "skills/clean-code", "clean-code", "1.4.0")
        write_skill(self.root, "skills/diataxis", "diataxis", "2.2.0")
        self.inspect = [
            inspect_report(
                "clean-code",
                "skills/clean-code",
                80,
                1272,
                2709,
                [
                    {"rel_path": "references/a.md", "exists": True},
                    {"rel_path": "references/b.md", "exists": True},
                    {"rel_path": "references/missing.md", "exists": False},
                ],
            ),
            inspect_report(
                "diataxis",
                "skills/diataxis",
                134,
                1234,
                2249,
                [
                    {"rel_path": "references/four-types.md", "exists": True},
                    {"rel_path": "references/info.md", "exists": True},
                ],
            ),
        ]
        self.diagnostics = [
            {
                "rule_id": "TRIG-001",
                "severity": "warning",
                "skill_name": "clean-code",
                "skill_dir": "skills/clean-code",
                "message": "weak description",
            }
        ]

    def build(self, summaries: list[dict], **kwargs) -> dict:
        defaults = dict(
            inspect_reports=self.inspect,
            diagnostics=self.diagnostics,
            summaries=[(Path(f"summary-{i}.json"), s) for i, s in enumerate(summaries)],
            root=self.root,
            repo="https://github.com/yufeiminds/effective-skills",
            commit="abcdef0123456789",
            tag="dogfood-2026-12-29",
            generated_at="2026-12-29T20:00:00Z",
            report_url="https://github.com/yufeiminds/effective-skills/actions/runs/1",
        )
        defaults.update(kwargs)
        return exporter.build_snapshot(**defaults)

    def test_full_snapshot_matches_dogfood_schema_contract(self) -> None:
        _, _, summary = make_cells()
        snapshot = self.build([summary])
        self.assertEqual(snapshot["schemaVersion"], "1.0")
        self.assertEqual(
            snapshot["repo"], "https://github.com/yufeiminds/effective-skills"
        )
        self.assertEqual(snapshot["commit"], "abcdef0123456789")
        self.assertEqual(snapshot["tag"], "dogfood-2026-12-29")
        self.assertEqual(snapshot["generatedAt"], "2026-12-29T20:00:00Z")

        skills = {skill["name"]: skill for skill in snapshot["skills"]}
        self.assertEqual(set(skills), {"clean-code", "diataxis"})
        clean = skills["clean-code"]
        self.assertEqual(clean["path"], "skills/clean-code")
        self.assertEqual(clean["version"], "1.4.0")
        self.assertEqual(
            clean["budget"],
            {"l1Tokens": 80, "l2Tokens": 1272, "l3Tokens": 2709, "l3Files": 2},
        )
        self.assertEqual(
            clean["lint"], {"errors": 0, "warnings": 1, "strictPassed": False}
        )
        self.assertEqual(
            skills["diataxis"]["lint"],
            {"errors": 0, "warnings": 0, "strictPassed": True},
        )

        self.assertEqual(len(snapshot["evalMatrices"]), 1)
        matrix = snapshot["evalMatrices"][0]
        self.assertEqual(matrix["skill"], "clean-code")
        self.assertEqual(matrix["benchmark"], "clean-code-skill-v1")
        self.assertEqual(matrix["model"], "glm-4.7-flash")
        self.assertEqual(matrix["cases"], 3)
        self.assertEqual(matrix["trials"], 1)
        self.assertAlmostEqual(matrix["baselinePassRate"], 0.333333)
        self.assertAlmostEqual(matrix["withSkillPassRate"], 1.0)
        self.assertAlmostEqual(matrix["deltaPassRate"], 0.666667)
        self.assertAlmostEqual(matrix["avgCostUsd"], 0.015)
        self.assertAlmostEqual(matrix["avgLatencyMs"], 1800.0)
        self.assertEqual(
            matrix["reportUrl"],
            "https://github.com/yufeiminds/effective-skills/actions/runs/1",
        )
        exporter.validate_snapshot(snapshot)

    def test_multiple_summaries_and_fallback_cell_pairing(self) -> None:
        _, _, summary1 = make_cells()
        base_cell = {
            "agent": "solver",
            "model": "glm-4.7-flash",
            "skill": "none",
            "mcp": "none",
            "benchmark": "diataxis-skill-v1",
        }
        cand_cell = {
            "agent": "solver",
            "model": "glm-4.7-flash",
            "skill": "diataxis",
            "mcp": "none",
            "benchmark": "diataxis-skill-v1",
        }
        summary2 = {
            "schema": "agore-eval.summary/v1",
            "run": {"id": "run_2", "evaluation": "diataxis-glm-ab", "trials": 2},
            "cells": [
                {
                    "cell": base_cell,
                    "totals": {
                        "results": 6,
                        "pass_rate": 0.5,
                        "cost_usd": 0.06,
                        "latency_ms": 1000,
                    },
                },
                {
                    "cell": cand_cell,
                    "totals": {
                        "results": 6,
                        "pass_rate": 1.0,
                        "cost_usd": 0.12,
                        "latency_ms": 2000,
                    },
                },
            ],
        }
        snapshot = self.build([summary1, summary2])
        matrices = {m["skill"]: m for m in snapshot["evalMatrices"]}
        self.assertEqual(set(matrices), {"clean-code", "diataxis"})
        self.assertEqual(matrices["diataxis"]["cases"], 3)
        self.assertEqual(matrices["diataxis"]["trials"], 2)
        self.assertAlmostEqual(matrices["diataxis"]["deltaPassRate"], 0.5)
        self.assertAlmostEqual(matrices["diataxis"]["avgCostUsd"], 0.015)
        self.assertAlmostEqual(matrices["diataxis"]["avgLatencyMs"], 1500.0)

    def test_rates_are_clamped_and_negative_costs_bounded(self) -> None:
        cells, comparisons, summary = make_cells(
            baseline_pass=1.5,
            with_skill_pass=-0.2,
            baseline_cost=-1.0,
            candidate_cost=-3.0,
            baseline_latency=-10,
            candidate_latency=-20,
        )
        summary["comparisons"][0]["delta_pass_rate"] = 4.5
        snapshot = self.build([summary])
        matrix = snapshot["evalMatrices"][0]
        self.assertEqual(matrix["baselinePassRate"], 1.0)
        self.assertEqual(matrix["withSkillPassRate"], 0.0)
        self.assertEqual(matrix["deltaPassRate"], 1.0)
        self.assertEqual(matrix["avgCostUsd"], 0.0)
        self.assertEqual(matrix["avgLatencyMs"], 0.0)
        exporter.validate_snapshot(snapshot)

    def test_delta_is_derived_when_missing(self) -> None:
        _, _, summary = make_cells(baseline_pass=0.2, with_skill_pass=0.9)
        del summary["comparisons"][0]["delta_pass_rate"]
        snapshot = self.build([summary])
        self.assertAlmostEqual(snapshot["evalMatrices"][0]["deltaPassRate"], 0.7)

    def test_summary_without_comparisons_yields_empty_matrices(self) -> None:
        _, _, summary = make_cells()
        summary["comparisons"] = []
        summary["cells"] = [summary["cells"][0]]
        snapshot = self.build([summary])
        self.assertEqual(snapshot["evalMatrices"], [])
        self.assertNotIn("reportUrl", json.dumps(snapshot["evalMatrices"]))

    def test_missing_versions_fall_back_to_zero(self) -> None:
        write_skill(self.root, "skills/bare", "bare", None)
        snapshot = self.build(
            [],
            inspect_reports=[
                inspect_report("bare", "skills/bare", 10, 20, 0, [])
            ],
            diagnostics=[],
        )
        self.assertEqual(snapshot["skills"][0]["version"], "0.0.0")
        self.assertEqual(snapshot["skills"][0]["budget"]["l3Files"], 0)

    def test_invalid_summary_schema_is_rejected(self) -> None:
        _, _, summary = make_cells()
        summary["schema"] = "agore-eval.summary/v0"
        with self.assertRaisesRegex(ValueError, "expected 'agore-eval.summary/v1'"):
            self.build([summary])

    def test_invalid_report_url_is_rejected(self) -> None:
        _, _, summary = make_cells()
        with self.assertRaisesRegex(ValueError, "reportUrl must be an http"):
            self.build([summary], report_url="not-a-url")


class CliTests(unittest.TestCase):
    def test_cli_writes_snapshot_file(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        write_skill(root, "skills/clean-code", "clean-code", "1.4.0")
        inspect_path = root / "inspect.json"
        lint_path = root / "lint.json"
        inspect_path.write_text(
            json.dumps(
                [
                    inspect_report(
                        "clean-code",
                        "skills/clean-code",
                        80,
                        1200,
                        500,
                        [{"rel_path": "references/a.md", "exists": True}],
                    )
                ]
            ),
            encoding="utf-8",
        )
        lint_path.write_text("[]", encoding="utf-8")
        _, _, summary = make_cells()
        run_dir = root / "runs/run_test"
        run_dir.mkdir(parents=True)
        (run_dir / "summary.json").write_text(
            json.dumps(summary), encoding="utf-8"
        )
        output = root / "runs/dogfood-snapshot.json"
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "--inspect",
                str(inspect_path),
                "--lint",
                str(lint_path),
                "--summary",
                str(run_dir),
                "--root",
                str(root),
                "--output",
                str(output),
                "--repo",
                "https://github.com/yufeiminds/effective-skills",
                "--commit",
                "abcdef0123456789",
                "--generated-at",
                "2026-12-29T20:00:00Z",
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("wrote", proc.stdout)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["schemaVersion"], "1.0")
        self.assertNotIn("tag", data)
        self.assertEqual(data["generatedAt"], "2026-12-29T20:00:00Z")
        self.assertEqual(data["skills"][0]["version"], "1.4.0")
        self.assertEqual(len(data["evalMatrices"]), 1)

    def test_cli_exits_nonzero_on_invalid_summary(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "inspect.json").write_text("[]", encoding="utf-8")
        (root / "lint.json").write_text("[]", encoding="utf-8")
        (root / "summary.json").write_text(
            json.dumps({"schema": "wrong"}), encoding="utf-8"
        )
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "--inspect",
                str(root / "inspect.json"),
                "--lint",
                str(root / "lint.json"),
                "--summary",
                str(root / "summary.json"),
                "--output",
                str(root / "out.json"),
                "--commit",
                "abcdef0",
            ],
            text=True,
            capture_output=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("error:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
