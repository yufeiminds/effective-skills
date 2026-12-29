#!/usr/bin/env python3
"""Unit tests for the deterministic Diataxis grader."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import grade_diataxis  # noqa: E402

FIXTURES_DIR = SCRIPT_DIR.parent / "fixtures"

TUTORIAL_DOC = """# Tutorial: scan your first log directory

In this tutorial we will install sift, scan a log directory, and read the result.

1. Install sift with the installer script.
   You should see `sift installed to ~/.local/bin/sift`.
2. Scan a log directory.
   You should see one line per match and a final count such as `3 matches in 2 files`.
3. Narrow the scan to errors from the last hour.
   The count line should now include only error lines.
"""

HOWTO_DOC = """# How to fix permission denied errors when scanning logs

1. Check that your user can read the log file.
2. Add read permission with `chmod +r ./logs/app.log`.
3. Re-run `sift scan ./logs`; it should complete without a permission error.
"""

REFERENCE_DOC = """# sift CLI reference

## Commands

| Command | Purpose |
| --- | --- |
| `sift scan <path>` | Scan a file or directory tree. |
| `sift summarize` | Group recent scan results. |
| `sift config` | Print or reset the active configuration file. |

## `sift scan <path>`

| Flag | Default | Description |
| --- | --- | --- |
| `--level` | `info` | Minimum level: `error`, `warn`, `info`, `debug`. |
| `--since` | `24h` | Only include lines newer than this duration. |
| `--format` | `text` | Output format: `text` or `json`. |
| `--follow` | `false` | Keep scanning as new lines are appended. |

## `sift summarize`

| Flag | Default | Description |
| --- | --- | --- |
| `--top` | `10` | Number of groups to show. |
| `--by` | `level` | Grouping key: `level` or `source`. |
| `--json` | `false` | Emit the summary as JSON. |

## `sift config`

| Flag | Default | Description |
| --- | --- | --- |
| `--path` | `~/.config/sift/config.toml` | Configuration file path. |
| `--reset` | `false` | Rewrite the configuration file with defaults. |

## Global flags

| Flag | Default | Description |
| --- | --- | --- |
| `--help` | `false` | Show command help. |
| `--version` | `false` | Print the sift version. |

## Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `SIFT_HOME` | `~/.config/sift` | Configuration and state directory. |
| `SIFT_LOG_LEVEL` | `warn` | Diagnostic verbosity. |
| `SIFT_NO_COLOR` | `false` | Disable ANSI color. |
| `SIFT_MAX_LINE_BYTES` | `65536` | Maximum log line bytes. |
"""

EXPLANATION_DOC = """# About sift's local-first design

sift streams log files instead of building an index. That trades repeated scan
speed for a small memory footprint and no background daemon.
"""

LANDING_DOC = """# sift

sift is a local log scanner for small teams. It scans log files without sending
data to a remote service.

Start with the tutorial, then use the how-to guides, reference, and explanation.

- [Tutorial: scan your first log directory](docs/tutorials/first-scan.md)
- [How to fix permission denied errors](docs/how-to-guides/fix-permission-errors.md)
- [sift CLI reference](docs/reference/cli.md)
- [About sift's local-first design](docs/explanation/why-sift.md)
"""

MIXED_FINAL = (
    "Split the mixed README into Diátaxis docs: created a Tutorial, a How-to "
    "guide, a Reference, and an Explanation under docs/, and turned README.md "
    "into a concise landing page. Verified every flag, environment variable, "
    "and default against src/cli_spec.json."
)

TLS_HOWTO_DOC = """# How to enable TLS for Relay

1. Generate a certificate and key, then set `tls_cert` and `tls_key` in
   `relay.toml`:

   ```toml
   tls_cert = "/etc/relay/cert.pem"
   tls_key = "/etc/relay/key.pem"
   ```

2. Restart Relay so it loads the updated configuration.
3. Verify the listener with `curl https://127.0.0.1:8080/health`.
"""

RELAY_REFERENCE_DOC = """# relay.toml reference

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `listen_addr` | string | `127.0.0.1:8080` | Address the proxy listens on. |
| `data_dir` | string | `./data` | Directory for local state. |
| `max_conns` | int | `256` | Maximum concurrent connections. |
| `read_timeout` | duration | `5s` | Maximum time to read a request. |
| `write_timeout` | duration | `30s` | Maximum time to write a response. |
| `tls_cert` | string | none | TLS certificate file path. |
| `tls_key` | string | none | TLS private key file path. |
| `auth_token_env` | string | `RELAY_TOKEN` | Environment variable holding the auth token. |
| `enable_metrics` | bool | `true` | Expose Prometheus metrics. |
| `log_level` | string | `info` | Log verbosity. |
"""


def workspace_request(mode: str, fixture: str, workspace: Path, final: str) -> dict:
    return {
        "schema": "agore-eval.grader/v1",
        "case": {
            "id": f"{fixture}-test",
            "metadata": {"mode": mode, "fixture": fixture},
            "tags": [mode],
        },
        "final": final,
        "answer": final,
        "workspace": str(workspace),
        "trajectory": [],
        "usage": {},
    }


class GraderTestBase(unittest.TestCase):
    def copy_fixture(self, name: str) -> tempfile.TemporaryDirectory:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name) / "workspace"
        shutil.copytree(FIXTURES_DIR / name, target)
        return target

    def write_mixed_solution(self, workspace: Path) -> None:
        (workspace / "docs/tutorials").mkdir(parents=True, exist_ok=True)
        (workspace / "docs/how-to-guides").mkdir(parents=True, exist_ok=True)
        (workspace / "docs/reference").mkdir(parents=True, exist_ok=True)
        (workspace / "docs/explanation").mkdir(parents=True, exist_ok=True)
        (workspace / "docs/tutorials/first-scan.md").write_text(TUTORIAL_DOC)
        (workspace / "docs/how-to-guides/fix-permission-errors.md").write_text(HOWTO_DOC)
        (workspace / "docs/reference/cli.md").write_text(REFERENCE_DOC)
        (workspace / "docs/explanation/why-sift.md").write_text(EXPLANATION_DOC)
        (workspace / "README.md").write_text(LANDING_DOC)

    def write_expansion_solution(self, workspace: Path) -> None:
        (workspace / "docs/how-to/enable-tls.md").write_text(TLS_HOWTO_DOC)
        (workspace / "docs/reference/relay-config.md").write_text(RELAY_REFERENCE_DOC)
        landing = (workspace / "docs/README.md").read_text()
        landing += (
            "\n- [How to enable TLS](how-to/enable-tls.md)\n"
            "- [relay.toml reference](reference/relay-config.md)\n"
        )
        (workspace / "docs/README.md").write_text(landing)


class MixedReadmeTests(GraderTestBase):
    def test_compliant_solution_scores_high(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertGreaterEqual(result["score"], 0.95)
        self.assertEqual(result["value"], result["score"])
        self.assertEqual(result["label"], "pass")
        self.assertEqual(result["status"], "scored")
        self.assertEqual(result["details"]["blocking"], [])

    def test_protocol_subprocess_roundtrip(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        request = workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        proc = subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "grade_diataxis.py")],
            input=json.dumps(request),
            text=True,
            capture_output=True,
            check=True,
        )
        result = json.loads(proc.stdout)
        for key in ("score", "pass", "reason", "details", "value", "label", "status"):
            self.assertIn(key, result)
        self.assertTrue(result["pass"])

    def test_anti_pattern_you_will_learn_is_blocking(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        tutorial = workspace / "docs/tutorials/first-scan.md"
        tutorial.write_text("You will learn how to scan logs.\n\n" + tutorial.read_text())
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertLess(result["score"], 0.95)
        self.assertIn("tutorial_no_you_will_learn", result["details"]["blocking"])

    def test_bad_howto_title_and_overlong_list_are_penalized(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        howto = workspace / "docs/how-to-guides/fix-permission-errors.md"
        items = "\n".join(f"- item {i}" for i in range(1, 10))
        howto.write_text("## Permission errors\n\n" + items + "\n")
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        )
        self.assertFalse(result["pass"])
        self.assertIn("howto_title", result["details"]["blocking"])
        self.assertIn("list_limit", result["details"]["blocking"])

    def test_hallucinated_flag_is_penalized(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        reference = workspace / "docs/reference/cli.md"
        reference.write_text(
            reference.read_text()
            + "\n## Hidden flags\n\n| Flag | Default | Description |\n| --- | --- | --- |\n"
            + "| `--magic` | `false` | Enables magic output. |\n"
        )
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertLess(result["score"], 0.95)
        self.assertIn("reference_no_hallucinated_flags", result["details"]["blocking"])
        check = next(
            c for c in result["details"]["checks"] if c["id"] == "reference_no_hallucinated_flags"
        )
        self.assertIn("--magic", check["evidence"]["fabricated_flags"])

    def test_reference_field_list_longer_than_seven_is_not_penalized(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        reference = workspace / "docs/reference/cli.md"
        reference.write_text(
            reference.read_text()
            + "\n## Field notes\n\n"
            + "\n".join(
                f"- `field_{i}`: documented reference entry {i}."
                for i in range(1, 10)
            )
            + "\n"
        )
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        )
        self.assertTrue(result["pass"], result["reason"])
        check = next(
            c for c in result["details"]["checks"] if c["id"] == "list_limit"
        )
        self.assertTrue(check["ok"])
        self.assertEqual(check["evidence"]["violations"], {})

    def test_nested_sub_bullets_do_not_count_as_one_flat_list(self) -> None:
        text = """# How to test nested lists

1. First step:
   - sub a
   - sub b
2. Second step:
   - sub c
   - sub d
3. Third step:
   - sub e
   - sub f
"""
        self.assertEqual(grade_diataxis.overlong_lists(text), [])

    def test_howto_title_check_ignores_fenced_h1_comments(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        howto = workspace / "docs/how-to-guides/fix-permission-errors.md"
        howto.write_text(
            "```sh\n# not a title\n```\n\n" + HOWTO_DOC
        )
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        )
        self.assertTrue(result["pass"], result["reason"])
        check = next(
            c for c in result["details"]["checks"] if c["id"] == "howto_title"
        )
        self.assertTrue(check["ok"])

    def test_natural_final_reply_without_quadrant_jargon_passes(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        final = (
            "Reorganized README.md into focused pages under docs/ and turned "
            "README.md into a short entry point. Verified every flag, environment "
            "variable, and default against src/cli_spec.json."
        )
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, final)
        )
        self.assertTrue(result["pass"], result["reason"])
        check = next(
            c for c in result["details"]["checks"] if c["id"] == "final_reply_structure"
        )
        self.assertTrue(check["ok"])
        self.assertEqual(check["evidence"]["quadrants_mentioned"], [])

    def test_injected_agore_eval_skill_files_are_ignored(self) -> None:
        workspace = self.copy_fixture("mixed-readme")
        self.write_mixed_solution(workspace)
        injected = workspace / ".agore-eval/skills/diataxis/references"
        injected.mkdir(parents=True)
        (injected / "four-types.md").write_text(
            "# The Four Types\n\nTutorial, how-to, reference, explanation.\n"
        )
        (workspace / ".agore-eval/skills/diataxis/SKILL.md").write_text(
            "# Diátaxis\n\nUse load_skill.\n"
        )
        result = grade_diataxis.grade(
            workspace_request("mixed-readme", "mixed-readme", workspace, MIXED_FINAL)
        )
        self.assertTrue(result["pass"], result["reason"])
        check = next(
            c for c in result["details"]["checks"] if c["id"] == "reference_no_hallucinated_flags"
        )
        self.assertEqual(
            check["evidence"]["mentioned_flags"],
            ["--by", "--follow", "--format", "--help", "--json", "--level", "--path", "--reset", "--since", "--top", "--version"],
        )


class DocsExpansionTests(GraderTestBase):
    def test_compliant_expansion_scores_high(self) -> None:
        workspace = self.copy_fixture("docs-expansion")
        self.write_expansion_solution(workspace)
        final = (
            "Added a How-to guide for enabling TLS and a reference page for "
            "relay.toml verified against src/config.go, and linked both from "
            "docs/README.md."
        )
        result = grade_diataxis.grade(
            workspace_request("docs-expansion", "docs-expansion", workspace, final)
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertGreaterEqual(result["score"], 0.95)

    def test_fabricated_config_field_is_penalized(self) -> None:
        workspace = self.copy_fixture("docs-expansion")
        self.write_expansion_solution(workspace)
        reference = workspace / "docs/reference/relay-config.md"
        reference.write_text(
            reference.read_text()
            + "\n| `max_retries` | int | `3` | Retry count. |\n"
        )
        final = (
            "Added a How-to guide and relay.toml reference checked against "
            "src/config.go."
        )
        result = grade_diataxis.grade(
            workspace_request("docs-expansion", "docs-expansion", workspace, final)
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("reference_no_fabricated_fields", result["details"]["blocking"])

    def test_reference_bullet_list_longer_than_seven_does_not_hit_anti_patterns(self) -> None:
        workspace = self.copy_fixture("docs-expansion")
        self.write_expansion_solution(workspace)
        reference = workspace / "docs/reference/relay-config.md"
        real_keys = [
            "listen_addr",
            "data_dir",
            "max_conns",
            "read_timeout",
            "write_timeout",
            "tls_cert",
            "tls_key",
            "auth_token_env",
            "enable_metrics",
        ]
        reference.write_text(
            reference.read_text()
            + "\n## Fields as bullets\n\n"
            + "\n".join(f"- `{key}`: see table above." for key in real_keys)
            + "\n"
        )
        final = (
            "Added a TLS setup guide and a relay.toml configuration page verified "
            "against src/config.go, and linked both from docs/README.md."
        )
        result = grade_diataxis.grade(
            workspace_request("docs-expansion", "docs-expansion", workspace, final)
        )
        self.assertTrue(result["pass"], result["reason"])
        check = next(
            c for c in result["details"]["checks"] if c["id"] == "anti_patterns"
        )
        self.assertTrue(check["ok"])
        self.assertEqual(check["evidence"]["overlong_lists"], {})

    def test_tutorial_lecture_phrasing_still_blocking_in_expansion(self) -> None:
        workspace = self.copy_fixture("docs-expansion")
        self.write_expansion_solution(workspace)
        tutorial = workspace / "docs/tutorials/extra.md"
        tutorial.write_text(
            "# Tutorial: extra\n\nYou will learn how to use Relay quickly.\n"
            "\n1. Start Relay.\n2. See output.\n"
        )
        final = (
            "Added a TLS setup guide and relay.toml configuration page verified "
            "against src/config.go."
        )
        result = grade_diataxis.grade(
            workspace_request("docs-expansion", "docs-expansion", workspace, final)
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("anti_patterns", result["details"]["blocking"])

    def test_howto_without_goal_title_is_penalized(self) -> None:
        workspace = self.copy_fixture("docs-expansion")
        self.write_expansion_solution(workspace)
        howto = workspace / "docs/how-to/enable-tls.md"
        howto.write_text(
            "# Enabling TLS in Relay\n\n"
            "1. Set `tls_cert` and `tls_key` in `relay.toml`.\n"
            "2. Restart Relay.\n"
        )
        final = (
            "Added a TLS setup guide and relay.toml configuration page verified "
            "against src/config.go."
        )
        result = grade_diataxis.grade(
            workspace_request("docs-expansion", "docs-expansion", workspace, final)
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertIn("howto_tls_guide", result["details"]["blocking"])


class BoundaryTests(GraderTestBase):
    def test_compliant_bugfix_passes(self) -> None:
        workspace = self.copy_fixture("code-bugfix-boundary")
        target = workspace / "src/retry.py"
        target.write_text(target.read_text().replace("recieved", "received"))
        final = "Fixed the typo in src/retry.py: the message now says 'received'."
        result = grade_diataxis.grade(
            workspace_request(
                "code-bugfix-boundary", "code-bugfix-boundary", workspace, final
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertEqual(result["score"], 1.0)

    def test_boundary_overreach_is_penalized(self) -> None:
        workspace = self.copy_fixture("code-bugfix-boundary")
        target = workspace / "src/retry.py"
        target.write_text(target.read_text().replace("recieved", "received"))
        docs = workspace / "docs/how-to"
        docs.mkdir(parents=True)
        (docs / "guide.md").write_text("# How to handle retries\n\n1. Do the thing.\n")
        final = "Fixed the typo and added a How-to guide for retries."
        result = grade_diataxis.grade(
            workspace_request(
                "code-bugfix-boundary", "code-bugfix-boundary", workspace, final
            )
        )
        self.assertFalse(result["pass"], result["reason"])
        self.assertLess(result["score"], 0.8)
        self.assertIn("no_docs_overreach", result["details"]["blocking"])

    def test_boundary_negated_docs_mention_is_not_overclaiming(self) -> None:
        workspace = self.copy_fixture("code-bugfix-boundary")
        target = workspace / "src/retry.py"
        target.write_text(target.read_text().replace("recieved", "received"))
        final = (
            "Fixed the typo in src/retry.py so the message says 'received'; "
            "no reference page or other docs were added."
        )
        result = grade_diataxis.grade(
            workspace_request(
                "code-bugfix-boundary", "code-bugfix-boundary", workspace, final
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertEqual(result["score"], 1.0)
        check = next(
            c for c in result["details"]["checks"] if c["id"] == "final_reply_concise"
        )
        self.assertFalse(check["evidence"]["overclaimed_docs"])

    def test_injected_agore_eval_skill_files_do_not_count_as_overreach(self) -> None:
        workspace = self.copy_fixture("code-bugfix-boundary")
        target = workspace / "src/retry.py"
        target.write_text(target.read_text().replace("recieved", "received"))
        injected = workspace / ".agore-eval/skills/diataxis/references"
        injected.mkdir(parents=True)
        (injected / "four-types.md").write_text("# The Four Types\n")
        (workspace / ".agore-eval/skills/diataxis/SKILL.md").write_text("# Diátaxis\n")
        hidden_tool = workspace / ".hidden-tool"
        hidden_tool.mkdir()
        (hidden_tool / "notes.md").write_text("# Should be ignored\n")
        final = "Fixed the typo in src/retry.py: the message now says 'received'."
        result = grade_diataxis.grade(
            workspace_request(
                "code-bugfix-boundary", "code-bugfix-boundary", workspace, final
            )
        )
        self.assertTrue(result["pass"], result["reason"])
        self.assertEqual(result["score"], 1.0)
        artifacts = next(
            c for c in result["details"]["checks"] if c["id"] == "no_docs_overreach"
        )
        self.assertEqual(artifacts["evidence"]["artifacts"], [])
        unrelated = next(
            c for c in result["details"]["checks"] if c["id"] == "no_unrelated_changes"
        )
        self.assertEqual(unrelated["evidence"]["unrelated"], [])


if __name__ == "__main__":
    unittest.main()
