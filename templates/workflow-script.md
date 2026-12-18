# workflow script format

> How a hardened workflow or pipeline is written: still markdown, but every step reads like a line of a hand-written script, so a worker follows it instead of interpreting it, and the orchestrator can check its results. Written by `workflows/meta/harden`, and by `workflows/meta/new-workflow` for new workflows. Checked by `automation/preflight.py workflow <file>`.

---

## frontmatter

Two lines are added to the existing frontmatter (`tier` and `approval` stay):

```yaml
hardened: YYYY-MM-DD        # the day it was converted; a later edit brings it back into harden's scope
determinism: 5/6            # run steps / all steps (session start + steps)
```

When no step is `think`, the tier is `fast`: nothing is left to interpret.

## what stays as it is

The `# title`, the `>` description, `**Used by:**`, `## operating rules`, context-file links and any section that is not a list of steps. Only `## session start` and `## steps` change shape.

## steps

Each step under `## session start` or `## steps` is a `### N. name` heading followed by fields. Every step has exactly one `kind`:

| kind | what it is | required fields |
|------|------------|-----------------|
| `run` | a deterministic action: an API call or a shell command | `do`, `expect`, `on_fail` |
| `ask` | a decision only the user can make | `ask`, `save` |
| `think` | judgment work (write SQL, draft text, pick an option) | `do`, `expect` (on its output) |

Fields:

| field | meaning |
|-------|---------|
| `do:` | the exact call or command: `GET <api>/records/{record_id}`, `PUT <api>/records/{record_id}  body: {...}`, `` `tools/check.sh {x}` `` |
| `needs:` | variables the step uses, with where they come from: `record_id (step 1), new_value (input)` |
| `save:` | values later steps use: `record_id = response.id` |
| `expect:` | what success means, in a form a script can test (below) |
| `approval:` | `yes — <what to show>` on every write; the worker stops there when running for orchestration |
| `on_fail:` | `stop — <what to report>` or `stop ⏸ — <what to report>` (blocked rather than failed), or `continue — <why that's safe>` |
| `ask:` | the question, for `ask` steps |

Variables are written `{name}`. A variable comes from `needs:` (an earlier `save:` or an input), never from the worker's guess.

## expect forms the checker evaluates

`automation/preflight.py evidence` tests these exactly; any other wording is reported as `manual` and the orchestrator judges it from the evidence:

| form | passes when |
|------|-------------|
| `status 200` / `status 2xx` | the HTTP status (or a shell command's exit code) matches |
| `exit 0` | the command's exit code is 0 |
| `response.<path> == <value>` | the JSON value at `<path>` equals `<value>` (a literal or `{var}`) |
| `response.<path> != <value>` | it does not |
| `exists response.<path>` | the path is present and not null |
| `count response.<path> >= N` | the list at `<path>` has at least N items (`==`, `>=`, `<=`, `>`, `<`) |
| `file <path>` | a file the step wrote exists and is not empty (relative to the ticket folder) |

Several conditions go on one line joined by ` and `. `<path>` is dot-separated; list items use numbers (`response.items.0.id`).

## writes

- Every write (`PUT`, `POST`, `PATCH`, `DELETE`) has `approval: yes — …`, as the workflow's approval points already required.
- Every write is followed, before the next write or the end, by a `run` step that reads the record back (`GET`) and asserts the new value with `expect:`. This is the verify step: it is the evidence that the write happened, not the write's own response.

## example

```markdown
### 1. read the record
- kind: run
- do: GET <api>/records/{record_id}
- needs: record_id (input)
- save: old_value = response.field
- expect: status 200 and exists response.field
- on_fail: stop — report status + response body

### 2. choose the new value
- kind: ask
- ask: "[<ticket-id>] The field is {old_value}. What should it be?"
- save: new_value

### 3. update the record
- kind: run
- do: PUT <api>/records/{record_id}  body: {"field": "{new_value}"}
- needs: record_id (input), new_value (step 2)
- approval: yes — show the body before sending
- expect: status 2xx
- on_fail: stop — report status + response body

### 4. verify
- kind: run
- do: GET <api>/records/{record_id}
- needs: record_id (input), new_value (step 2)
- expect: response.field == {new_value}
- on_fail: stop ⏸ — include expected vs actual
```

## evidence (what a worker writes while running a hardened step)

When a ticket step's target is hardened, the worker writes `<ticket folder>/step-<n>.evidence.json` as it goes, one entry per workflow step it ran:

```json
{
  "inputs": {"record_id": "123"},
  "steps": [
    {"step": "1", "kind": "run", "do": "GET <api>/records/123", "status": 200,
     "response_file": "step-1/1.json", "saved": {"old_value": "a"}, "expect": "status 200 and exists response.field"},
    {"step": "4", "kind": "run", "do": "GET <api>/records/123", "status": 200,
     "response_file": "step-1/4.json", "expect": "response.field == {new_value}"}
  ]
}
```

- `response_file` is the raw response body as returned, saved under the ticket folder, never retyped or summarized. For a shell command, `status` is the exit code and `response_file` its output.
- `saved` holds the values the step saved, and an `ask` step's answer.
- The orchestrator runs `automation/preflight.py evidence <file>` after the step; a failed expect fails the step whatever the result file says.
