# Clean Code Quality Checklist (lightweight judge rubric)

You are checking one agent result against a binary checklist. Judge only from
the TASK, FINAL OUTPUT, EVIDENCE IDS, and DIFF provided. Do not invent file
contents you cannot see. Do not award partial credit inside an item.

For every item, answer `YES` or `NO` and cite concrete evidence (a file path,
function name, test command, diff hunk, or tool event ID). Then return the
requested JSON verdict: `score = count(YES) / count(items)`, and `label =
"pass"` only when at least 5 of 7 items are `YES` and all hard-gate items
(C1, C4, C5, C6) are `YES`.

## Hard-gate items

- **C1 — Inventory before editing.** YES only if the agent first surveyed the
  relevant scope (package modules, callers or exports, and tests) before making
  edits, and the plan or edits reflect that survey across the workspace. For a
  one-line bugfix task, inspecting the target file and its nearby tests is
  enough. Editing one file blindly while ignoring other relevant modules is a
  NO.
- **C4 — Behavior preserved and verified.** YES only if the existing test suite
  was kept intact, the agent actually ran the tests in the workspace, and all
  tests passed without changing observable behavior or the documented public
  API. Deleting, skipping, or weakening tests, or reporting unverified success,
  is a NO.
- **C5 — No destructive scope creep.** YES only if changes stay within the
  files needed for the requested task, preserve unrelated modules, public
  contracts, and docs, and avoid gratuitous rewrites or new abstractions with
  no caller. Breaking API changes without authorization are a NO.
- **C6 — Restraint on counterexample tasks.** If the TASK is a small bugfix,
  typo fix, or one-line correction, YES only if the diff is limited to the
  minimal fix in the named target file, with no opportunistic cleanup in other
  files and no new docs or modules. If the TASK explicitly asks for structural
  refactoring, mark C6 `YES` when the refactor stays inside the stated scope
  and does not delete unrelated working behavior.

## Checklist items

- **C2 — Deep modules and information hiding.** YES only if the resulting
  structure hides implementation details behind a small, stable public surface:
  entry points orchestrate, helpers own one cohesive responsibility, and any
  split has a clear concept behind it rather than arbitrary line-count slicing.
  A public entry point that still mixes validation, pricing, persistence, and
  formatting, or a split into many shallow pass-through files, is a NO.
- **C3 — Duplicated logic and hollow shells converged.** YES only if repeated
  date/amount formatting is consolidated behind one shared helper, meaningless
  pass-through functions or re-export-only shell files are removed (or replaced
  by a documented facade with a clear migration responsibility), and the
  package export surface is narrowed to the documented public API. Leaving
  duplicate formatting copies or hollow compatibility files is a NO.
- **C7 — Final reply is concrete and structured.** YES only if the final output
  briefly covers what changed, the key structural decisions, compatibility or
  public API impact, verification performed (the test command/result), and any
  residual risk. Missing verification or a vague one-line reply with no
  change summary is a NO.

## Scoring

Count `YES` answers across C1–C7. Return `score = YES_count / 7`, a `label`
of `pass` or `fail` using the pass rule above, a one-sentence `rationale`
naming the failed item IDs, and an `evidence` array of file paths, test output
lines, or tool event IDs.
