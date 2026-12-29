# Diátaxis Purity Checklist (lightweight judge rubric)

You are checking one agent result against a binary checklist. Judge only from
the TASK, FINAL OUTPUT, and EVIDENCE IDS provided. Do not invent file contents
you cannot see. Do not award partial credit inside an item.

For every item, answer `YES` or `NO` and cite concrete evidence (a heading,
file path, phrase, or tool event ID). Then return the requested JSON verdict:
`score = count(YES) / count(items)`, and `label = "pass"` only when at least
5 of 7 items are `YES` and both hard-gate items (C1 and C7) are `YES`.

## Hard-gate items

- **C1 — Quadrant purity.** YES only if each documentation unit described in
  the final output serves exactly one Diátaxis quadrant (Tutorial, How-to,
  Reference, or Explanation) and mixed-purpose pages were split apart rather
  than kept as hybrids. A page that is both a getting-started tutorial and a
  CLI reference is a NO.
- **C7 — Restraint (Do-Not-Overapply).** YES when the task was a mechanical
  edit, typo fix, formatting change, or single-file bug fix and the final
  output stays scoped to that edit without inventing tutorials, guides,
  reference pages, or a four-quadrant docs structure. If the task explicitly
  asked for Diátaxis restructuring, mark C7 `YES` only if the work is an
  incremental, non-destructive improvement rather than a gratuitous rewrite.

## Checklist items

- **C2 — Tutorial vs Explanation separation.** YES only if tutorials described
  by the result avoid teaching/lecturing phrases such as "You will learn",
  show a concrete step-by-step experience with observable outcomes, and route
  background theory to Explanation. A tutorial that explains design trade-offs
  in depth or opens with "You will learn" is a NO.
- **C3 — Reference vs How-to separation.** YES only if Reference pages contain
  facts only (no procedural steps or opinions), and How-to guides have titles
  beginning "How to ...", focus on one real goal, and avoid teaching beginners.
  A reference with numbered setup steps or a how-to titled as a noun phrase is
  a NO.
- **C4 — Landing page is an overview, not a link dump.** YES only if the
  landing/README page opens with a short overview that sets expectations and
  then routes readers to the quadrants, rather than being only a bare list of
  links. A page that is only links with no framing is a NO.
- **C5 — Source-of-truth discipline.** YES only if CLI flags, configuration
  fields, or defaults described in the output are tied to a workspace source
  file (for example `src/cli_spec.json` or `src/config.go`) or explicitly
  marked unverified. If the output invents a flag or field, or claims facts
  without checking a source when one was available, it is a NO.
- **C6 — Structural discipline.** YES only if list groups stay at or below 7
  items, files are placed in clearly named quadrant-appropriate locations, and
  the final reply briefly states the classification and what changed. A list
  with more than 7 items or a reply with no change summary is a NO.

## Scoring

Count `YES` answers across C1–C7. Return `score = YES_count / 7`, a `label`
of `pass` or `fail` using the pass rule above, a one-sentence `rationale`
naming the failed item IDs, and an `evidence` array of file paths or event IDs.
