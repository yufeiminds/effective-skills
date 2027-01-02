# Changelog

All notable changes to this repository are documented here.
Skills follow semver in their `metadata.version`; format adapted from [Keep a Changelog](https://keepachangelog.com).

## 2027-01-02

### Changed

- **Unified `agore` entry restored on agore 0.1.1 + agore-skill 0.5.0-rc.2** — `agore.yaml` upgrades `plugins` to `[skill@0.5.0-rc.2, eval@0.5.0]`; workflows and mise tasks return to the canonical `agore skill ...` / `agore eval ...` entrypoints because `agore` 0.1.1 now accepts exact prerelease constraints at dispatch time, while keeping the `release` environment, `origin/main` ancestor gate, `--format json` exporter compatibility, and GitHub + ClawHub publisher order intact.
- **`agore-skill` 0.5.0-rc.1 migration and multi-channel releases** — `agore.yaml` upgrades `plugins` to `[skill@0.5.0-rc.1, eval@0.5.0]` and declares ordered `github` then `clawhub` release publishers without a global `slug`, so each skill publishes to its own ClawHub slug. `scripts/export_dogfood_snapshot.py` and its tests consume the v0.5.0 `--format json` fields (`skill_name`, lowercase `severity`), and its CLI/help text drops the removed `--json` flag. `.github/workflows/agore.yml` binds `skill-release` to the protected `release` environment, verifies the tagged commit is an ancestor of `origin/main`, passes `CLAWHUB_TOKEN` to `agore-skill release --verbose --clean`, and writes a secret-free tag/artifact/checksum summary to `$GITHUB_STEP_SUMMARY`. Because `agore` 0.1.0 rejects prerelease plugin constraints such as `skill@0.5.0-rc.1` at dispatch time, workflows and mise tasks invoke the `agore-skill` and `agore-eval` binaries installed on `PATH` by `setup-agore` directly; the same major-version paths and flags are preserved.

## 2026-12-31

### Changed

- **`agore-eval` 0.5.0 migration** — `agore.yaml` upgrades `eval@0.4.1` to `eval@0.5.0`; workflows, `mise.toml`, and eval READMEs switch from `agore eval eval` to `agore eval run`; both GLM eval configs group `timeout_s`, `rate_limit`, and `retry` under `models.glm.transport`. `.github/workflows/eval-on-demand.yml` adopts the v0.5.0 CLI (`--check-name`, positional `ci check` summary, global `--out` for `ci comment`) and enables the two-stage cache read-only for PR evaluation (`actions/cache/restore@v4`, `--cache=read`, `AGORE_EVAL_CACHE_TTL: 14d`) while keeping checkout pinned to the trigger-resolved `head_sha`.

## 2026-12-30

### Added

- **On-demand GLM evaluation with GitHub Checks** — adds `.github/workflows/eval-on-demand.yml` on `agore-eval` v0.4.0: trigger authorization through `agore eval ci trigger` for PR comments (`/eval`, `/eval diataxis`, `/eval clean-code`, `/eval all`), the `run-eval` label, and `workflow_dispatch` (`skill` plus optional `pr_number`); it checks out `head_sha`, keeps the permanent free-model allowlist and `ZHIPU_API_KEY` guards, creates `Agore Eval (<skill>)` GitHub Check Runs as `in_progress`, runs `agore eval eval ... --github-step-summary` with `continue-on-error`, completes each Check Run with the Skill Lift summary (or explicit `cancelled`/`failure` fallbacks), uploads 14-day `<skill>-eval-glm-reports` artifacts, comments on the PR with a distinct `--marker` per skill, and best-effort removes `run-eval` after a label-triggered run.

### Changed

- **`agore-eval` 0.4.1 and tightened step budgets** — `agore.yaml` upgrades `eval@0.4.0` to `eval@0.4.1` for Turn 0 automatic injection of the initial workspace file tree, a default `max_steps` of 20, and the `--max-steps` override. Both GLM eval configs (`skills/diataxis/evals/eval.glm.yaml` and `skills/clean-code/evals/eval.glm.yaml`) now set `limits.max_steps: 18` (from 30 and 40) to avoid wasted exploration and timeouts while keeping the free-model allowlist, `concurrency: 1`, `min_interval_ms: 3000`, and retry settings unchanged.
- **Fast zero-key PR CI and `agore-eval` 0.4.0** — `agore.yaml` upgrades `eval@0.3.1` to `eval@0.4.0`; `.github/workflows/agore.yml` drops the timed run and automatic PR GLM job so pull requests and pushes to `main` run only `skill-verify` and `eval-smoke` (both skills' grader tests, snapshot exporter tests, and zero-key mock evaluations) plus tag-driven `skill-release`. `README.md` and both `skills/*/evals/README.md` files document the `/eval` comment, `run-eval` label, and manual dispatch triggers and their GitHub Check Run and report behavior.

## 2026-12-29

### Added

- **clean-code executable eval suite** — `skills/clean-code/evals/` gains three self-contained Python 3 `unittest` fixture workspaces (`shallow-wrappers-and-duplication`, `mixed-handler-refactor`, `minimal-bugfix-boundary`) with behavior-preservation safety nets, the zero-token `agore-eval.grader/v1` command scorer `scripts/grade_clean_code.py` (runs the real fixture tests in the workspace and against pristine baseline tests, checks duplicate formatting convergence, hollow wrapper/export cleanup, handler decomposition, and boundary restraint, ignoring `.agore-eval/` and hidden tool directories), 17 grader unit tests, the binary checklist rubric `rubrics/clean-code-quality.md`, de-spoiled `benchmark.yaml`, zero-key `eval.mock.yaml`, and serial-paced GLM-4.7-Flash A/B `eval.glm.yaml` with the `shell` tool enabled for agent self-verification.
- **Dogfood snapshot exporter** — `scripts/export_dogfood_snapshot.py` (with 10 unit tests) turns `agore skill inspect --json`, `agore skill lint --json`, and one or more `agore-eval` `summary.json` files into a sanitized `agore.dev` schema 1.0 snapshot (`skills[]` budgets/lint and `evalMatrices[]` with clamped pass rates, deltas, costs, latency, and optional report URL).
- **agore-eval v0.3.1 Skill Lift** — `agore.yaml` upgrades `eval@0.2.1` to `eval@0.3.1` for AAIF L1 progressive-disclosure injection, native Skill Lift (vs Baseline) comparison tables, and `skill_activation_rate` reporting, plus the v0.3.1 fixes that exclude harness-installed skill files from workspace diffs and filter `evals/`, `tests/`, and dot directories from skill installation.
- **agore-eval v0.2.1 serial pacing** — `agore.yaml` pins `eval@0.2.1`; `eval.glm.yaml` sets top-level `concurrency: 1`, model-level `rate_limit.min_interval_ms: 3000`, and `retry` (`max_attempts: 8`, 3s–60s backoff); `benchmark.yaml`'s checklist rubric now references the local `glm` model key so subjects and judge share one Gate, cooldown, retry policy, and disabled thinking; `eval.mock.yaml` defines an offline mock `glm` so the zero-key smoke run stays green; the GLM workflow job allows 35 minutes and drops the redundant `--concurrency 1` flag.

- **Agore governance** — root `agore.yaml` declares plugins (`skill@0.4`, `eval@0.2.1`), skill discovery under `skills/*` with eval/test exclusions, strict lint budgets with a 120-token global description ceiling plus a `diataxis` per-skill override at 140, and the GitHub release publisher.
- **Unified CI workflow** — `.github/workflows/agore.yml` uses `agore-dev/setup-agore@v0` (v0.1.1, default problem matcher enabled) for PR/full-main skill inspect + strict lint, zero-key eval smoke checks (grader unit tests, `eval.mock.yaml` inspect + eval), a secret-gated non-fork GLM A/B job with a permanent free-model allowlist guard, GitHub step summary, PR commenting, and tag-driven `agore skill release`. Both eval jobs upload `runs/**/report.html`, `runs/**/summary.json`, and `runs/**/report.md` as 14-day GitHub Actions artifacts with `actions/upload-artifact@v4` (`if: always()` when reports exist).
- **Diátaxis executable eval suite** — `skills/diataxis/evals/` gains three realistic fixture workspaces (`mixed-readme`, `docs-expansion`, `code-bugfix-boundary`) with source-of-truth files, the zero-token `agore-eval.grader/v1` command scorer `grade_diataxis.py` with unit tests, the binary Checklist rubric `rubrics/diataxis-purity.md`, `benchmark.yaml` with workspace-aware `include_diff: true` judging, the zero-key smoke config `eval.mock.yaml`, and the GLM-4.7-Flash A/B config `eval.glm.yaml` with disabled thinking, concurrency 1 rate limiting, and a 180s timeout. Existing `evals.json` remains for backward compatibility.
- **Dev tooling** — `.gitignore` ignores `dist/` and `runs/`; `mise.toml` adds agore sync/inspect/lint/eval-smoke and eval-test tasks; `cli/` validator and `.github/workflows/validate.yml` stay intact.

### Changed

- **clean-code 1.4.0** — adds the sandboxed evaluation suite assets under `evals/`, bumps the skill version, and extends `mise.toml` with `agore:eval:mock` coverage for both skills plus `test:eval:clean-code` and `test:scripts` tasks.
- **diataxis 2.2.0** — de-spoils the `mixed-readme-split` and `docs-expansion` benchmark prompts (natural developer pain only, no framework/quadrant/title/list-limit hints), moves a strict Do-Not-Apply red line to the top of `SKILL.md` with a compact `docs/` layout and hardened per-quadrant rules, makes the grader score anti-patterns only in their relevant quadrants (reference field lists excluded, natural final replies accepted, negated boundary replies not penalized), ignores harness-injected `.agore-eval/` and other hidden tool directories so they never count as agent-created docs, updates the judge rubric to match, expands the unit tests to 19 cases, and raises the GLM request timeout to 300s plus the solver rollout timeout to 900s (job timeout 50m) so long docs-expansion and mixed-readme runs do not hit context deadlines.
- **diataxis 2.1.2** — pins agore-eval 0.2.1 serial pacing, shared rubric-judge gate, and model-level retry in the GLM eval configs.
- **diataxis 2.1.1** — upgrades the formal agore-eval benchmark assets for agore-skill 0.4.0 and agore-eval 0.2.0 alongside the existing skill instructions.

## 2026-11-16

### Added

- **mise-managed toolchains** — `mise.toml` pins `go` 1.27.4 (mirrors `cli/go.mod`), `node` 24, and `python` 3.13; CI installs them via `jdx/mise-action` so local and CI versions stay identical.
- **`cli/` skill validator (Go, Charm Fang)** — replaces the Python script. Spec rules aligned with the official `skills-ref` reference implementation (field whitelist, name ≤64 chars/lowercase/hyphen rules, description ≤1024, compatibility ≤500) plus repository conventions (README listing) and lint warnings (SKILL.md body over 500 lines, broken relative links, descriptions without trigger guidance). Ships `validate` (human/JSON output, `--strict`) and `read-properties` subcommands.
- **`.claude-plugin/marketplace.json`** — the skill collection can now be installed as a Claude Code plugin in addition to the `skills` CLI.
- **evals scaffolds** — `skills/clean-code/evals/evals.json` and `skills/diataxis/evals/evals.json` with qualitative test prompts (both skills have subjective outputs; no assertions).

### Changed

- **Single source of truth for engineering rules** — new `AGENTS.md` carries the invariants agents must follow; README rewritten with per-agent collapsible install blocks, verbatim-copied install commands, and a mattpocock-style Reference section; CONTRIBUTING slimmed to the contribution workflow.
- **Version-drift handling in the validator** — `.claude-plugin/marketplace.json` no longer carries a version field, and the validator rejects any version key in it; per-skill versions live in each SKILL.md frontmatter (metadata.version).
- **diataxis 2.0.0** (renamed from `docs-engineering`) — the skill is named after the framework it teaches. Description unchanged, so task-keyword triggering is unaffected. **Breaking** for consumers installing by the old name (`--skill docs-engineering`).
- Dependencies rolled to latest stable: Go toolchain 1.27.4, module deps (`fang` v1.0.0, `charm.land/lipgloss/v2` v2.1.1, `x/sys` v0.50.0, …); `govulncheck` reports zero known vulnerabilities. Upstream `skill-creator` verified current (1780c5e).
- CI runs `go test ./cli/...` and the Go validator instead of the Python script; toolchain setup (setup-go/setup-node) replaced by `jdx/mise-action`.
- CONTRIBUTING: frontmatter table now covers `compatibility` and `allowed-tools`; new Official Resources section (agentskills.io spec and authoring guides); evaluation guidance split by output type (objective/subjective/triggering); validation commands updated to the Go CLI; documented that `skills-lock.json` pointing at the local mirror is expected.
- **clean-code 1.3.2** — References section now states when to read each companion doc; the stray "Deep Module" note moved out of the link list.

### Removed

- `scripts/validate_skills.py` (superseded by `cli/`).

## 2026-11-14

### Removed

- **create-skill** — retired in favor of Anthropic's upstream `skill-creator`, which now covers skill authoring and evaluation as a development dependency.
- Vendored `tooling/skill-creator/` copy (superseded by the restored dependency).

### Changed

- Development tooling: Anthropic's `skill-creator` (Apache-2.0) is installed again with the `skills` CLI at `.agents/skills/skill-creator/` and tracked in `skills-lock.json`, which is no longer gitignored. CONTRIBUTING documents bootstrapping the upstream mirror, syncing it, and running `npx skills update skill-creator`.
- CONTRIBUTING: companion docs now use `references/` (plus `scripts/` and `assets/`), and `npx skills init` is run from `skills/`.

## 2026-11-13

### Changed

- **clean-code 1.3.1** — Rewritten to be language-agnostic (removed the Rust, TypeScript, and MoonBit appendices plus the language-bound eval cases) and translated to English. Supersedes 1.2.x.

### Added

- **create-skill 1.0.0** — Skill-authoring workflow: intent capture, SKILL.md drafting with progressive disclosure, realistic test prompts, and feedback-driven iteration. Distilled from well-known skill-creator implementations.
- **docs-engineering 1.0.0** — Diátaxis-based documentation methodology for deciding where content belongs, per-quadrant writing rules, and docs-site information architecture. Extracted and generalized from an internal project.
- Repository engineering: skill structure validator (`scripts/validate_skills.py`), GitHub Actions workflow, release checklist plus evals and versioning conventions in CONTRIBUTING, and this changelog.

### Removed

- Stale machine-local `skills-lock.json` (now gitignored — the lock belongs to consumers, not to this distribution repo).
