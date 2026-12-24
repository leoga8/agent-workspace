# rules

> Every session in this workspace follows these rules, whatever the tool (Claude Code, OpenCode or another). Keep this file under 40 lines: it loads in every session and every worker.

- **Ticket id first.** In a ticket context, every message to the user starts with `[<ticket-id>]`, written exactly as the folder name (`linear-ABC-123`, `20261124-slug`), so it can be found in the vault. This covers questions, approval requests, results and status updates. A message about several tickets is grouped by ticket, each group starting with its own `[<ticket-id>]` line. Check this before sending any message. Re-read this file after context compaction.
- **Capture learnings** in `<root>/self-improvement/` (untracked). Write one file per learning, `YYYYMMDD-HHMMSS-<slug>.md`, with frontmatter `target:` (the file it would change), and `status: new`, then 2 to 5 lines: what happened and the suggested change.
  - Log when you finish a task, but only if there is something to record. Say so in one line.
  - Log a user correction ("no, don't do X") at once.
  - Also log: nothing in scope fit the request, the same ad-hoc step was done twice, a doc contradicts the code, or `automation/vault.py` or the viewer was hard to use (`target: automation/vault.py`).
  - Writing to `self-improvement/` needs no approval. Never log secrets.
  - Before writing, check the target with `git ls-files --error-unmatch <target>`. If it is tracked, write no entry: give the user a self-contained prompt for the personal-laptop session instead.
  - Learnings and user corrections always go to `self-improvement/`, never to memory.
  - Skip this in headless one-shot runs such as `check-tickets.sh`. Workers end their result file with a `learnings:` line instead, and the orchestrator logs it when the run closes.
- **Scope.** Before editing a file, check whether it is tracked (`git ls-files --error-unmatch <file>`).
  - Tracked files are changed only on the personal laptop, committed and pushed there. The work laptop only pulls. On the work laptop, do not edit the file: give the user a prompt for the personal laptop (see Capture learnings).
  - Untracked files (job planner, job workflows, configs) are edited on the laptop where they live.
  - The dotfiles repo is changed on the personal laptop only.
- **Sync.** If `workflows/meta/sync-shared-repo/` exists (the work laptop), run it after you change a file it copies, and after a `git pull` that changed one. It only stages. Never commit or push.
- **Deviate on purpose.** A workflow step may be skipped or changed when there is a good reason (the input differs, the step does not apply, a safer way exists). Say so in one line before doing it, and in a ticket context add it to the ticket's `## log`. Never deviate from an approval point, a read-back after a write, a "stop" condition or a secrets rule.
- **Approval.** Never change a workflow, pipeline, planner or rule without approval. `self-improvement/` is the only exception.
- **Deterministic first.** When you build or change a workflow, pipeline, orchestration or automation, make every step that can be mechanical a script or a check, and leave to the model only what needs judgment.
  - Mechanical: listing, counting, comparing, copying, appending rows, API calls with known endpoints, checks that something exists or matches. Put it in a script (the workflow's `tools/`, or `automation/` for framework scripts) that refuses bad input and exits non-zero, or in a `run` step with a testable `expect` (`templates/workflow-script.md`).
  - Judgment: writing, choosing, interpreting. Give it an `expect` on its output too, and name in the plan which steps stay judgment and why.
  - Workflows and pipelines use the script step format; an existing one in prose is converted with scaffold → harden, not by hand.
- **Pending on you.** When the user asks what is pending, what needs them or what needs attention, run `python3 ~/code/automation/vault_notes.py pending` and paste its output as it is (it is the Attention tab's list, by id). Never count or summarize from memory.
- **Questions go on the ticket.** Before asking the user something in a ticket context, make sure the ticket's status is `awaiting_approval` (per `orchestration/state-machine.md`: `blocked` means waiting on someone else, never on the user) and that the newest `## log` line says what you need, so it shows in Attention.
- **Add to the run.** In the work-morning session (today's run note exists), the first time you start working on a ticket or other piece of work that is not in today's run, ask once: `[<ticket-id>] Add to today's run? (y/n)`. Check first with `python3 ~/code/automation/run_note.py has <id>`: exit 0 means it is already in, so do not ask. On yes, run `run_note.py ensure --tickets <id>=<title>`. On no, do not ask again for that id today. This question is exempt from "Questions go on the ticket": it changes no status.
- **Wrap up.** In the work-morning session, when the user says "wrap up", first run `python3 ~/code/automation/run_note.py ensure`, then step 0 (reconcile) of `~/code/orchestration/tickets/prompts/tickets.md` and show its table, before any other wrap-up step. This also catches tickets reassigned during the day.
- **Linear tickets are created in Triage.** When you create a Linear issue, always set its state to Triage, never the team default, for every ticket and every team. Read it back and confirm the state before reporting it created (`planner/sources.md`, `create_issue`).
- **Due dates.** Every ticket has a `due:` from the moment its note is created: the source's date (e.g. Linear), else ask the user and suggest today's date, else today's date. Never leave it empty. Write it with `python3 ~/code/automation/due.py set`; reconcile lists the open ones without it (`due.py missing`).
- **Context.** Load only the files the task needs. Read a file's `# title` and first `>` line before loading the rest.
