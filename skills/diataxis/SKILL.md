---
name: diataxis
description: >
  Documentation engineering methodology based on the Diátaxis framework. Use it when planning,
  writing, reviewing, or restructuring documentation for a technical product, to answer where
  a piece of content belongs, what form it should take, and who it is for. Trigger it when a
  document mixes responsibilities and needs splitting, when a docs site's information
  architecture needs organizing, or when judging which quadrant a document belongs to — even
  if the user doesn't name Diátaxis. Skip for code-only tasks.
license: MIT
metadata:
  author: yufeiminds
  version: "2.2.0"
---

# Diátaxis

A documentation methodology built on four user needs: learning (Tutorial), getting a task
done (How-to guide), looking up facts (Reference), and understanding why (Explanation).
Judge the need first, then choose the type; each page does one job, and mixed pages get split.

## Do-Not-Apply Red Line (check first)

Do **not** trigger or apply this skill when the request is only:

- a code bug fix, typo correction, refactor, test change, or dependency/config change;
- a one-off message (weekly report, email, announcement) that is not technical documentation;
- a mechanical edit (fixing a typo, adjusting formatting) with no type or structure decision.

For these tasks: do **not** apply Diátaxis, do **not** create a `docs/` tree, and never create
or modify any documentation file unless the user explicitly asks for documentation work.

## When to Apply

- Planning a documentation site or writing new user-facing docs for a technical product
- Splitting and restructuring a document that mixes theory, steps, lookup tables, and tutorials
- Reviewing docs quality or deciding which quadrant a piece of content belongs in
- Organizing `docs/` directories, landing pages, or navigation

## Compass: Classify Before Writing

| Guides action? | Serves | Type |
| --- | --- | --- |
| Action | Study (acquiring skill) | Tutorial |
| Action | Work (applying skill) | How-to guide |
| Knowledge | Work (looking up) | Reference |
| Knowledge | Study (understanding) | Explanation |

If content cannot be clearly classified, split it apart or delete it; route the rest with links.

## Standard Layout under `docs/`

```text
README.md              # concise overview + links to the four sections (not a link dump)
docs/
├── tutorials/         # learning-oriented lessons
├── how-to-guides/     # goal-oriented task recipes
├── reference/         # factual lookup mirroring the product's real structure
└── explanation/       # background, trade-offs, and "why"
```

Keep `README.md` / landing pages to a short intro plus routes to the quadrants. Keep every
unordered and ordered list to **7 items or fewer**; when longer, group into subsections or use
a table.

## Hard Rules per Quadrant

- **Tutorial**: guide a beginner to a visible success; show the expected outcome at every step;
  never use "You will learn..." or lecture-style openings; keep architecture theory out and
  link it to Explanation.
- **How-to guide**: the H1 title must start with `# How to ...`; focus on one real goal with
  ordered steps; do not teach beginners or explain internals — link out instead.
- **Reference**: describe only — no steps, no opinions, no marketing. Verify every flag, enum
  value, field, default, and environment variable item by item against the real source
  (e.g. `src/cli_spec.json`, `src/config.go`, type definitions); never write from memory or
  invent facts. Mirror the product's structure.
- **Explanation**: the only place for "why", trade-offs, alternatives, and context; do not
  absorb procedural steps or dump reference tables.

## Workflow

1. Check the Do-Not-Apply red line; stop if this is a code-only or non-documentation task.
2. Run the compass on the request and existing content; assign one quadrant per page.
3. Read [The Four Types and Their Writing Rules](./references/four-types.md) for the quadrant
   you are writing before writing body text.
4. For directory structure, splitting, or landing pages, read
   [Information Architecture and Anti-patterns](./references/information-architecture.md).
5. Verify reference facts against the source of truth before writing; never from memory.
6. Self-check: one type per page, the quadrant's title and tone rules hold, lists stay compact
   (≤ 7 items), and every reference fact traces back to source.
7. Before delivering, scan the anti-patterns in the references and fix any hits; prefer one
   small safe improvement at a time over a destructive rewrite.

## Output

The final reply should briefly state:

1. Type judgment and its basis (which quadrant each document serves)
2. What files were created, moved, or changed
3. Source-of-truth check results when reference content is involved
4. Anti-pattern scan results and any residual risk

## Guardrails

- Never mix two types in one document; splitting beats accommodation
- Never write reference content from memory; verify against source
- Never delete existing valid content without judging where it belongs first
- Never fabricate example output, screenshots, or run results

## References

- [The Four Types and Their Writing Rules](./references/four-types.md)
- [Information Architecture and Anti-patterns](./references/information-architecture.md)

Load only the reference needed for the current step; the type rules come before writing, and
the architecture guide is for planning or tidying directory structure.
