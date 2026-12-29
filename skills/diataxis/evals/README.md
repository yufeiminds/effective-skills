# Diátaxis evaluation assets

`evals.json` is the original qualitative prompt scaffold and is kept for
backward compatibility. The `agore-eval` suite below is the formal executable
evaluation asset for this skill.

## Files

- `benchmark.yaml` — three realistic workspace cases (`mixed-readme`,
  `docs-expansion`, `code-bugfix-boundary`) with natural, de-spoiled prompts so
  the `none` baseline is not handed the Diátaxis playbook. It runs the
  zero-token command scorer `scripts/grade_diataxis.py` and the binary
  checklist rubric `rubrics/diataxis-purity.md`.
- `eval.mock.yaml` — zero-key CI smoke test. A scripted mock model writes a
  compliant fixture solution so the workspace, builtin agent, and deterministic
  command scorer run end to end without any API key.
- `eval.glm.yaml` — A/B benchmark (`matrix.skill: [none, diataxis]`) against
  the free-tier `models.dev:zhipuai/glm-4.7-flash` model with pinned serial
  execution, 3s request pacing, shared rubric-judge gate, and long 429 retry.
- `fixtures/` — small source-backed workspaces; `src/cli_spec.json` and
  `src/config.go` are the source of truth for reference accuracy checks.
- `scripts/grade_diataxis.py` — deterministic anti-hallucination command
  scorer implementing `agore-eval.grader/v1`.
- `scripts/test_grade_diataxis.py` — unit tests for compliant, anti-pattern,
  hallucinated-flag, and boundary-overreach samples.

## Commands

```shell
python3 -m unittest discover -s skills/diataxis/evals/scripts -p 'test_*.py' -v
agore eval inspect skills/diataxis/evals/eval.mock.yaml
agore eval eval skills/diataxis/evals/eval.mock.yaml --out runs --quiet

# Local GLM free-tier A/B run (needs ZHIPU_API_KEY):
ZHIPU_API_KEY=... agore eval eval skills/diataxis/evals/eval.glm.yaml --out runs
```

In CI, `eval-smoke` runs the zero-key mock suite on pull requests and pushes to
`main`, while `.github/workflows/eval-on-demand.yml` runs the GLM A/B evaluation
on `/eval diataxis`, the `run-eval` label, or manual dispatch, uploading
`runs/**/report.html`, `runs/**/summary.json`, and `runs/**/report.md` as
14-day GitHub Actions artifacts.
