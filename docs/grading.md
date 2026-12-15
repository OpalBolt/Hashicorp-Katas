---
icon: material/clipboard-check-outline
---

# How grading works

The grading skill checks your work against the slice file, including its tasks
and Explain questions. It reads your source artifacts and capture log without
running your configuration.

## Submission layout

Use one folder for each slice:

```text
submissions/
  terraform/
    00-block-types/
    01-workflow/
      code/
      evidence/
        capture.jsonl
      warmup/
      answers.md
    02-state/
    03-modules/
  vault/
    00-foundations/
    01-vault-first-contact/
    02-vault-server/
    03-dynamic-secrets/
    04-pki-transit/
  terraform-vault/
    01-terraform-vault/
    02-ci/
  adversary/
    01-advisory/
```

Copy the previous slice's `code/` into the new slice, then extend it.
Keep each slice's artifacts, answers, and capture log in its own folder.
Keep final code and authored task artifacts, including Markdown findings,
in `code/`. Keep the capture log and graded-task manual captures in `evidence/`.
Warm-up artifacts, including the warm-up's manual captures, stay in `warmup/`.
Slices that start a new tool track can start with an empty `code/` folder.

Warm-up artifacts use the provisional path
`submissions/<track>/<slice>/warmup/`. Keep that folder separate from the
graded task's `code/` folder. Do not use warm-up output as graded-task code or
evidence. Entries the capture log records while you work in `warmup/` support
the warm-up only. Run warm-up commands from inside `warmup/`. Each log entry
records its working folder.

## Starters and warm-ups

A Starter is material the guide provides before a task. It never satisfies a
`Done when` on its own. The learner must author the required result and provide
the evidence that the task asks for.

A Starter is either:

- a **Scaffold**, an intentionally incomplete structure with blanks for the
  learner to author
- a **Fix-it starter**, a deliberately broken structure for the learner to
  repair

Each Scaffold blank must have a corresponding `Done when` line. A blank can be
a value, a block, or a whole file.

Starters are allowed in any slice. They must not provide the completed answer.
Slices after the foundations slice (`00`) must not include working examples.
A working example is not a Starter.

A slice has one required Warm-up. It comes before the graded Task that
introduces the slice's main new skill. A slice that teaches two unrelated
skills can have a second Warm-up. The Warm-up uses a Starter and a different
mini-problem. It has its own concise `Done when` and its own evidence. Grade
the Warm-up and the graded Task as separate units. The graded Task keeps its
existing task number.

For a Starter task or Warm-up, `Done when` and `Evidence` apply to the learner's
completed artifact, not merely to filled blanks or supplied material. The
grader checks every requirement against the relevant artifacts and capture log
entries.
For text-only tasks, the authored artifact itself can prove the requirement,
such as a diagram in Markdown.

## Evidence format

Evidence is three things: your source artifacts in `code/`, your slice's
`evidence/capture.jsonl`, and any artifact a task explicitly asks for, such as
a Markdown finding or a manually captured command output.
No template, per-check write-up, or file conversion is required.

Activate a session with `source scripts/session.sh` from the repo root, then
run your commands through `tfw`, for example `tfw plan` or `tfw apply`. The
wrapper records each command with its time, working folder, exit status, and
output in `evidence/capture.jsonl`.
Routine `init`, `plan`, and `apply` runs are recorded for you.
Do not write manual logs for them; no separate capture file is needed.

Every recorded command lands in the same append-only log. Entry order is the
history: an earlier entry sits above a later one. Before-and-after results and
historical events such as import, migration, destroy, locking, and denied
requests are proven by that order, not by separate filenames.

Executable tasks require entries from your own run when the task asks for
runtime proof. The grader reads source and authored artifacts in `code/` first.
It maps each `Done when` line to log entries by content and chronological
order, so you never name files and never repeat a `Done when` line. It uses the
log for results that source files cannot prove, such as created resources, a
denied request, or an earlier state of a resource.

Keep enough context to identify the command, working folder, and relevant
environment. Put any context the output omits in a short Markdown file in
`code/`.

The capture denylist stops the wrapper from recording commands that print
secrets in clear text, such as a raw state read or a `-json` variant. The
refusal message names why. That refusal is a guard, not a substitute for
review: review the capture log before you share it. Redact secrets and any
values the task excludes. Keep raw sensitive output outside the repository.

Do not submit raw state, saved plans, tokens, or private keys.

Failed attempts and retries in the capture log are evidence of exploration, not
grounds for a penalty.

### Terraform evidence without duplicate logs

You do not need separate initialization or apply logs for routine resource
creation and updates. The session already records those commands. Submit the
configuration and `.terraform.lock.hcl`, and run the checks the task asks for.
A successful plan entry also shows that the working folder was initialized.
The lock file records the selected provider version.

The presence of a `.tfstate` file alone does not prove a successful apply.
An apply can save partial state before failing. State can also remain after
destroy or become stale when resources change outside Terraform.
Keep raw state locally or in its backend, not in the submission.
Record only the relevant addresses, identifiers, or attributes, with secrets
removed.

Keep plans locally when a task asks you to review proposed actions. Keep log
entries for historical events that final state cannot prove, such as migration,
locking, import, or destroy. Keep failure results and before-and-after checks
when requested. Later tasks may change or remove resources, so run each check
while it is available.

### Manual capture

A task may ask you to capture output yourself. Manual capture is also the
fallback when no capture wrapper is installed. The wrapper covers Terraform and
the AWS CLI only. For tools it does not cover, such as the Vault CLI, capture
output yourself with this section's syntax and keep the file in `evidence/`.
Capture output with `>` or `tee`, or move an existing capture into `evidence/`.
The workflow warm-up teaches this skill. These examples show capture syntax
only. Replace `your-check` with your own command. Run from the slice's
submission folder after creating `evidence/`.

```bash
your-check > evidence/task-01-check.txt 2>&1
your-check 2>&1 | tee evidence/task-01-check.txt
```

These are alternatives. `>` and `tee` overwrite an existing file.
`2>&1` includes error output. Check the original command's exit status.
In Bash, `set -o pipefail` prevents `tee` from hiding a command failure.

## Explain answers

Each Explain question gives a situation, asks one question, and lists what a
solid answer covers. The list names the points to address, not the answer.
Answer in your own words. Use the situation, not a definition from the docs.

Write one answer for each question in `answers.md`:

```markdown
# Explain

## Explain 1
Answer:

## Explain 2
Answer:
```

## Grading checklist

The grading skill:

1. Reads the slice file, submission folder, relevant source files, and the
   capture log.
2. Checks every `Done when` line against source files and `evidence/capture.jsonl`,
   mapping lines to entries by content and order.
3. Accepts failed attempts and retries in the log as exploration evidence.
4. Reports checks it cannot verify without running your configuration.
5. Reports each task as `PASS`, `PARTIAL`, or `FAIL`.
6. Names the exact unmet line and explains why it is unmet.
7. Judges each Explain answer as `solid`, `shallow`, or `wrong`.
8. States what an incomplete Explain answer is missing.

Evidence does not turn a failed check into a pass.
The grader may reject evidence that does not prove the claim.

## Use the grader

The portable skill lives at `.agents/skills/grader/SKILL.md`.
Open an AI harness with access to this repository and your submission files.
If the harness discovers `.agents/skills/`, ask it to use `grader`.
Otherwise, ask it to read the skill file directly and follow its instructions.
Automatic discovery depends on the harness.

For example:

```text
Read .agents/skills/grader/SKILL.md and follow it.
Grade the terraform track in submissions/terraform/.
```

Replace `terraform` with `vault`, `terraform-vault`, or `adversary`.
You can also request one slice, such as `terraform/01-workflow`, or the capstone.
Track grading covers the numbered slices listed in the guide, not preview pages.
The grader reports missing work instead of silently skipping it.
It reports results in the conversation and leaves your submission unchanged.

## Hints

For a failed task, the grading skill gives exactly one hint.
The hint names one concept to study. It does not give a fix, a command, or solution code.
If you still cannot explain the result, redo the task.

Ask the grading skill to grade only. Asking it to write a solution removes the learning goal.

## Grades

| Grade | Meaning |
|---|---|
| PASS | Every `Done when` line is true and supported by evidence. |
| PARTIAL | Some lines are true. Other lines are missing or unproven. |
| FAIL | The task is not met, or its evidence does not prove the result. |
