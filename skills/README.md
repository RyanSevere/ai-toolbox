<!--
################################################################################
# File: README.md
# Path: {PROJECT_ROOT}/skills/README.md
# Created by: Ryan Severe
# Created: 2026-11-09
# Last Updated: 2026-12-18
# Description: What a skill is - a procedure invoked by intent, as against a
#              rule applied by scope - and how the skill files are written.
################################################################################
# ===========================================================================
#
#
#            "~,
#                *m,
#                   *9m;
#                       *%pg
#                          "YRWu
#                              *9$&w
#                                  *R$&w
#   ;j]@@W;                   *w,      79&&w;
#   :|*%MT"                     7&&w,      ?78BWw
# . ,|*       -p     ~            *R$$$gw,     '*MU@m,
#            =W/?*%NMWgw             *T&$F ,@w;     "*4[%m,
#              7R$$$$$$$$g          yg$$Gg$@@Hh!j ,w     "*w|j=,
#       ..     ]K@ww[T$Fff            >*MB&&@@Hh ]hk{!!~^     "*v'
#          '|;, *M@@&&$P                 $$&@HHH\  ` ;w,,   ,~""
#            "|jj]]%@F"                  ]$@@H, ;*M%P)a$$C  c
#           . :|j[M"                     ]@@HHr TfR4&$NE*,/~<'
#             `!||j]@@@A`                ]@@Hh~ *TT"" "* ^ r  '~
#                *ojKM"                  l@Hh~  "*|"'   /        `
#                                        @HHkC ,;!"
#                                       ]HHhr/|!"'
#                                       #Hhr!||"
#                             ,@r       hkr!||'
#                                      [k{|!"
#                                     (r!!"        r
#                                     !!"        r
#                                      ";      /
#                                             '
#                                            '
# ===========================================================================
-->

# Skills

Skills are **procedures invoked by intent**. Rules are **constraints applied by
scope**. Keep them separate.

| | Rules (`rules/`) | Skills (`skills/`) |
|---|---|---|
| Nature | constraints | procedures |
| Triggered by | file scope, or always | what the user asked for |
| Shape | "always do X" | inputs, steps, outputs |
| Loaded | passively | on match |

---

## Schema

Source files are named `procedure.md` so the source tree stays inert. The renderer
writes them out as `SKILL.md` in the target.

```yaml
---
name: skill-name
description: >-
  What it does. Then the trigger contract: "Use when the user says any of:
  <literal phrases>", or otherwise wants <outcome>.
---
```

Two required keys. `name` matches the directory. **`description` is machine-facing** -
it is the routing interface, not a caption. Write it for the router that has to
decide whether to load this skill, which means naming the literal phrases a
person would actually type.

Body carries the procedure: preconditions, steps, outputs, failure modes.

**`sessions:` is optional** and names the kinds of session the skill is rendered
for, as on an agent seed. Absent, it is `[interactive]`: the skill renders to
`.cursor/skills/`, `.github/skills/` and `.claude/skills/` and nowhere else. A skill that lists
`factory` also renders to `factory/skills/<name>/` on a `factory: true` target,
in factory mode, and reaches a role only if that role's agent seed lists it under
`skills:`. A skill without `interactive` is not rendered for interactive tools at
all. Never under `.agents/skills/`: OpenCode loads that folder even with project
config disabled, so a skill there would reach a headless role.

---

## Composition

Skills may dispatch to other skills. A front-door skill classifies the request
and routes to a specialist rather than handling everything itself. Prefer that
over one skill with six branches.

---

## What belongs here

A procedure that gets re-explained from scratch each time it comes up. If a
sequence of steps has been walked through more than twice, it is skill-shaped.

Not everything is. A skill for something done once is overhead.

---

## Current skills

| Skill | Covers |
|---|---|
| `repo-audit` | Principal-engineer review of a repo, producing filed issues |
| `sync-rules` | Render a profile's rules into a consuming repo |
| `handoff` | Write or pick up the note one session leaves so another can continue the work |
| `spec-gate` | Check an agent-ready ticket or a factory `SPEC.md` against the spec format, refusing every rule it breaks |
| `ticket-review` | Have a ticket that passed the spec gate read for sense by a new read-only reviewer each round, record the verdict on the ticket, and run the daily review batch |
| `exchange` | Coordinate chats live in one repository at once through an exchange log, appending through a locked tool so no entry is lost |
| `delegate` | Hand settled work to a subagent through a written brief, and review its result before anything ships |
| `route-change` | Decide whether a change to rule source belongs in the core or a profile, and audit a profile's seeds for items that read as core |
| `product-docs` | Write or backfill a product's standing documents from templates, with the expected set derived from `docs/products.yaml` |
| `terminal-walkthrough` | Walk the operator through a runbook or terminal process at runbook level, one fenced block per command, reading the result before the next batch |

A profile documents its own skills in a `README.md` beside their seeds.
