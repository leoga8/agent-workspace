# ticket state machine

> States, transitions, and who may trigger each. The current state is the ticket note's `status` frontmatter; every transition appends a line to `## log`.

---

## states

| status | meaning |
|--------|---------|
| `new` | ticket note exists, no plan yet |
| `planned` | `## plan` written by a planner |
| `awaiting_approval` | plan (or a step's approval point) shown to the user, waiting |
| `approved` | user approved the plan; ready to run |
| `running` | steps are executing |
| `blocked` | needs a human — missing input, `needs_human: true`, or a step stopped at an approval point |
| `failed` | a step failed; see `## log` |
| `done` | all steps succeeded; outbound updates may still be pending in `## drafts` |
| `reported` | approved drafts were sent to the external system (or there was nothing to send) |
| `cancelled` | dropped by the user |
| `handed_off` | the ticket was assigned to someone else in the source; it is no longer the user's. The note stays as history |

---

## transitions

| from | to | actor | when |
|------|----|-------|------|
| — | `new` | planner / user | ticket note created (template, ticket mode, or fetched by orchestration) |
| `new` | `planned` | planner | `## plan` written |
| `planned` | `awaiting_approval` | orchestration | plan included in a run's approval summary |
| `awaiting_approval` | `approved` | **user** | explicit approval |
| `awaiting_approval` | `planned` | **user** | user asks for a re-plan (planner rewrites `## plan`) |
| `approved` | `running` | orchestration | first step starts |
| `running` | `running` | orchestration | a step finishes and the next starts |
| `running` | `blocked` | orchestration | approval point reached, missing input, or needs human |
| `running` | `failed` | orchestration | a step failed |
| `running` | `done` | orchestration | last step succeeded |
| `blocked` | `approved` | **user** | blocker resolved — resume from the next unfinished step |
| `failed` | `planned` | **user** | re-plan |
| `failed` | `approved` | **user** | retry the failed step as-is |
| `done` | `reported` | orchestration, after **user** approval | drafts sent, or nothing to send |
| any | `cancelled` | **user** | — |
| `done`, `reported`, `cancelled`, `handed_off` | `planned` | **user** | the ticket is reopened: the user says so, or the source shows it open again and assigned to the user (reconcile proposes it). Do it with `reopen.py` (see "reopening a closed ticket") |
| any except `reported`, `cancelled` | `handed_off` | **user** | the source shows the ticket assigned to someone else (reconcile proposes it); log who it went to |

Any transition not in this table is not allowed. Transitions marked **user** require an explicit instruction from the user in the current session.

---

## log line format

Append under `## log`, newest last:

```
- YYYY-MM-DD HH:MM | <from> → <to> | <actor> | <note>
```

`actor` is `user`, `orchestration`, or the planner name. Keep notes to one line; put detail in `## outputs`.

---

## reopening a closed ticket

`done`, `reported`, `cancelled` and `handed_off` are the closed states. A closed ticket goes back to work only through `→ planned`, by the **user**, and only by `python3 ~/code/automation/reopen.py <ticket note> --why "<reason>" [--external-status <state>]`. The script refuses any other status, so a `running` or `blocked` ticket is never "reopened".

- The script sets `status: planned`, removes `needs_human: true`, moves the old `## plan` to `## history` (`### plan until YYYY-MM-DD (reopened from <status>)`), leaves `## plan` empty, and logs `<from> → planned | user | reopened: <why>`. Drafts and outputs stay as history; closed drafts (`- [-]`, `- [x]`) are never reopened.
- The planner then re-plans in ticket mode (**3. fetch and plan** in the tickets prompt). It `get`s the ticket first, so the note's `## ticket` section and `external_status` are current. The new plan is scored and approved like any other; the earlier calibration row keeps its `final`, and the new plan gets its own row.
- A reopened ticket joins today's run through `run_note.py ensure --tickets`.
- Reconcile proposes a reopen when the source shows the ticket open and assigned to the user, and the note is closed and shows a different state:
  - `done` or `reported` or `cancelled` and the note's `external_status` is a closed state (`Done`, `Canceled`, `closed`): the ticket was reopened in the source.
  - `handed_off` and the live assignee is the user again.
  - A ticket the user dropped locally (`cancelled` with an open `external_status`) is not proposed: it is still open in the source because the user chose not to work it.
- `reported → planned` needs the user because the earlier close was a decision. Nothing reopens a ticket on its own.

---

## open drafts when a ticket closes

A ticket's drafts are finished only when it is `reported`, `cancelled` or `handed_off`. At `done` they may still wait for approval, so leave them open.

- `done → reported`: mark every draft still `- [ ]` as `- [-]` and end it with `(cancelled YYYY-MM-DD: not sent when reported)`.
- any → `cancelled`: mark every draft still `- [ ]` as `- [-]` and end it with `(cancelled YYYY-MM-DD: ticket cancelled)`.
- any → `handed_off`: mark every draft still `- [ ]` as `- [-]` and end it with `(cancelled YYYY-MM-DD: ticket handed off to <name>)`, and remove any `needs_human: true` line from the note. A handed-off ticket gets no calibration `CAL close` call, since it says nothing about the plan.
- The date comes from `date`. This applies to every route into these states, including the reconcile step when a ticket was closed outside the run.
- A plan change (re-plan) cancels the open drafts it supersedes in the same edit: mark each such `- [ ]` as `- [-]` and end it with `(cancelled YYYY-MM-DD: superseded by re-plan)`. Drafts the new plan still needs stay open.

---

## dry-run policy

Orchestration never sends anything outside the vault on its own.

- Comments, replies and status changes for external systems are written under `## drafts` as:
  ```
  - [ ] <source>: <action> — <content or target status>
  ```
- Only drafts the user explicitly approves are sent (tick the box or approve in chat), per `~/code/planner/sources.md`. After sending, change `- [ ]` to `- [x]` and add the time.
- This stays in place until the user explicitly changes this policy.
