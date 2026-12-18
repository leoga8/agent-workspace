# confidence score

> How a plan worker scores its plan from 0 to 100, how the score maps to the `low | med | high` level, and how the tickets orchestration logs scores against outcomes to calibrate an auto-approval threshold. Read by `orchestration/tickets/prompts/tickets.md`. Personal: never synced to the shared repo, and `planner/core.md` keeps its own `confidence` line unchanged.

---

## the score

`automation/calibration.py score <ticket note> --catalog <catalog> [--judge <key>:"<why>"]...` computes it. Start at 100, subtract every deduction that applies, floor 0. The script applies the mechanical ones; the planner decides only the judgment ones and passes them as `--judge`.

| deduction | when | decided by |
|-----------|------|-----------|
| −20 each | each problem `preflight.py plan` reports (a missing path, input or `success`, a path not in the catalog, a hardened workflow with a write and no verify step) | script |
| −10 | any step is `deep` | script |
| −10 | more than 2 steps, or steps in more than one domain | script |
| −10 | not every step's workflow is hardened | script |
| −10 | the target/option has no row in `<vault>/raw/calibration.md` yet | script |
| −15 | `target-mismatch`: the target is not one exact pipeline option, or the step needs more than one | planner (`--judge`) |
| −15 | `ambiguous`: no clear ask, or no acceptance criteria you could check | planner (`--judge`) |
| −10 | `missing-input`: an input the plan needs is missing or has to be fetched by hand | planner (`--judge`) |

The script writes two lines under `## plan` (replacing earlier ones):

```markdown
- confidence: med
- confidence_score: 70   # preflight: pass · hardened: n · target: <pipeline>/<option> · not hardened (0/1) −10, first time for this target −10, ticket is ambiguous … −10
```

The comment is data the other commands read (`preflight`, `hardened`, `target`): don't edit it by hand.

## the level

`confidence:` is the band of the score, never chosen separately: `0–49 low`, `50–79 med`, `80–100 high`. It keeps the `low | med | high` values `core.md` defines.

## would auto-approve

`calibration.py shadow <ticket note>` (also printed by `score`) answers `yes` when all of these hold, else `no — <the first that fails>`:
- `confidence_score >= AUTO_APPROVE_THRESHOLD`
- preflight passed
- `needs_human: false`
- every step's workflow is hardened
- the target is in `AUTO_APPROVE_TARGETS`, or that list is empty and the mode is `shadow`

Settings come from `<root>/automation/settings.env` over `settings.example.env`:

| setting | values | default |
|---------|--------|---------|
| `AUTO_APPROVE_MODE` | `off` (no column, no log), `shadow` (column and log; the user still approves everything), `on` (not implemented yet: behaves like `shadow`) | `shadow` |
| `AUTO_APPROVE_THRESHOLD` | 0–100 | `90` |
| `AUTO_APPROVE_TARGETS` | space-separated `<pipeline>/<option>` or workflow names | empty |

## the calibration log

`<vault>/raw/calibration.md`, created by `calibration.py log` on first use. Columns: `date | ticket | target | score | level | preflight | hardened | shadow | decision | reason | final | drafts_edited`.

- `calibration.py log <note> --decision approved|re-planned|rejected [--reason <word>]`: one row per plan the user decides on, built from the note's `confidence_score` line. A re-planned ticket gets a new row with the new plan. Suggested reasons: `target`, `scope`, `inputs`, `tier`, `wrong`, `later`.
- `calibration.py close <ticket-id> --final done|blocked|failed|cancelled` and `--drafts-edited y|n` fill those columns on the ticket's latest row.
- Never edit rows by hand. The `vault.py` Calibrate tab reads this table.

## reading the numbers

A threshold is worth trusting for a target when, over at least 20 rows for it, the `shadow = y` rows were approved as planned and ended `done` with no edited drafts at least 95% of the time. The Calibrate tab shows this as the shadow false-positive rate (shadow `y` but re-planned, rejected, failed, blocked or drafts edited).
