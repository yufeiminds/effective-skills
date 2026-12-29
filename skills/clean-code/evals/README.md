# Clean Code evaluation assets

`evals.json` is the original qualitative prompt scaffold and is kept for
backward compatibility. The `agore-eval` suite below is the formal executable
evaluation asset for this skill.

## Files

- `benchmark.yaml` — three realistic Python fixture cases
  (`shallow-wrappers-and-duplication`, `mixed-handler-refactor`,
  `minimal-bugfix-boundary`) with natural developer prompts, the zero-token
  command scorer `scripts/grade_clean_code.py`, and the binary checklist rubric
  `rubrics/clean-code-quality.md`.
- `eval.mock.yaml` — zero-key CI smoke test. A scripted mock model writes a
  compliant refactor for the shallow-wrappers fixture so the workspace, builtin
  agent (with the `shell` tool), and deterministic grader run end to end
  without any API key.
- `eval.glm.yaml` — A/B benchmark (`matrix.skill: [none, clean-code]`) against
  free-tier `models.dev:zhipuai/glm-4.7-flash` with serial execution, 3s
  request pacing, shared rubric-judge gate, and long 429 retry.
- `fixtures/` — tiny self-contained Python 3 `unittest` workspaces; each has a
  real test suite as the behavior-preservation safety net.
- `scripts/grade_clean_code.py` — deterministic structural and behavior grader
  implementing `agore-eval.grader/v1`.
- `scripts/test_grade_clean_code.py` — unit tests for compliant solutions,
  broken tests, leftover duplication/shells, boundary overreach, and injected
  `.agore-eval/` files.

## Commands

```shell
python3 -m unittest discover -s skills/clean-code/evals/scripts -p 'test_*.py' -v
agore eval inspect skills/clean-code/evals/eval.mock.yaml
agore eval eval skills/clean-code/evals/eval.mock.yaml --out runs --quiet

# Local GLM free-tier A/B run (needs ZHIPU_API_KEY):
ZHIPU_API_KEY=... agore eval eval skills/clean-code/evals/eval.glm.yaml --out runs
```

In CI, `eval-smoke` runs the zero-key mock suite on pull requests and pushes to
`main`, while `.github/workflows/eval-on-demand.yml` runs the GLM A/B evaluation
on `/eval clean-code`, the `run-eval` label, or manual dispatch, uploading
`runs/**/report.html`, `runs/**/summary.json`, and `runs/**/report.md` as
14-day GitHub Actions artifacts.
