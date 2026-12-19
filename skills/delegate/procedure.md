---
name: delegate
description: >-
  Hand a settled piece of work to a subagent and take back a result you can trust:
  when to delegate, which model, the brief, the stop rules, and the review before
  anything ships. Use when the user says any of: "give that to a sub-agent", "have a
  worker build it", "delegate this", "spin off a worker", or when a settled plan is
  bigger than a few tool calls, or a read-only search would pull large files into the
  main session's context.
argument-hint: the settled work, and where it is specified
---

# Delegating to a subagent

The main session designs, decides, drafts for the operator's review and verifies.
A subagent executes a plan that is already settled, or does research too large to
read in the main session. Its report is all the main session takes back, so the
brief decides the quality and the review decides whether it ships.

## When to delegate

- **Delegate:** a settled build, a batch of tool-driven writes (ticket posts,
  renders, commits in one worktree), a test run, or read-only research over many
  files or a long page. The win is largest when the reading is large and the report
  is small.
- **Keep:** anything that needs a decision, anything that needs this conversation's
  context to judge, and anything a few tool calls settle - a brief costs more than
  that.
- **Model:** the cheaper model for execution and bounded research; the main model
  for anything the operator will rely on without re-reading, such as a handoff seed
  or a spec.

## The brief

Write it to a file in the workstream's scratch directory, so it can be reviewed and
reused, and pass the path. It carries:

1. **Spec:** the ticket or document that is binding, and which of its sections.
2. **Where:** the exact worktree and branch, and "work only here".
3. **Hard rules:** never push, never open a pull request, never merge; edit files
   with edit tools only - no heredocs, no `python -c` writes; one command per call;
   no background process left running; the profile's commit rules (trailers,
   identity); in a public repository, no profile names anywhere, and synthetic
   fixtures only; for a session at the highest effort, or with fan-out on: the usage
   stop from the profile's usage conventions, and how the session reads its usage.
4. **Build steps**, in order, with the decisions already made, and the component files
   the spec's `## Structure` gives. Anything left open is a stop condition, not a
   choice for the worker.
5. **Tests:** one failing-then-passing test per behaviour. **Paste the failing run;
   a report without it is incomplete.** Name the suite command, minus anything that
   cannot run locally, and name CI as the run of record for that part. Run locally
   any linter the consuming profile gates on.
6. **Stop and report:** on the spec's escalation conditions, and on any design
   question the brief does not answer.
7. **Report:** commits, before and after test lines, one line per step, every
   deviation, the diff stat - under a word cap.

## Review before anything ships

The worker's report is a claim. Before pushing:

- Read the diff of the logic that matters, not just the stat.
- Search the diff for names the repository must not carry; check commit trailers and
  author.
- Check the merge against the current base, and whether a release is in flight on it.
- Spot-check the report's pointers and numbers; re-run one test or the live behaviour
  yourself where that is cheap.
- Name every deviation the worker reported, and either accept it out loud or fix it.

Only the main session pushes, opens the pull request and reports to the operator.

### Compare the change with the repository's own code

After the main session's own reading of the diff, and before the push that opens the pull
request, and so before a merge is asked for, a fresh reviewer compares the finished change
with the repository's structure, methods and coding approach. It is the `auditor` role,
with a strong model named in the call. It did not write the change or the brief. The
reviewer does not judge the ticket's design, which was settled before the build.

It runs when either of these holds, and is skipped otherwise:

- The change adds behaviour. A rename, a move, a comment, a document or a test on its own
  does not.
- A file the change touches keeps growing: the change makes it longer, and so did each of
  the last three commits to that file on the base branch. A file with fewer than three
  commits does not count. Exactly three growing commits counts as growing; two do not. A
  history that cannot be read counts as growing, so the check runs rather than being
  skipped.

One review covers the whole change, however many of its files keep growing. A change edited
after the review is reviewed again only when the edit adds behaviour.

The reviewer can run nothing, so the main session hands it: the whole diff against the base
branch, written to a file; the path of the worktree; the ticket; the examples file; and the
structure rule. It also says why the check ran, with the commits that show the growth when
growth is the reason. It does not hand over the conversation.

The examples file is `.github/good-examples`: one line per example, as `path: what it
shows`, with `#` for a comment. A session proposes three to five examples for a repository,
and the operator approves them. Later changes to the file go through a pull request. A line
that is neither blank nor a comment and has no colon is reported and skipped.

With no examples file, or an empty one, the reviewer checks against the structure rule only,
and its report says the list is missing. An example whose path no longer exists is reported,
and the others are still used. With neither an examples file nor a rendered structure rule
there is nothing to compare against: the check is reported as not done, never as a pass.

A finding quotes the new code, names the example or rule it departs from, and says what that
costs. One without all three is not counted. "No findings" is a good result. A major finding
is fixed before the merge is asked for. If the builder's session disagrees, it goes to the
operator with both sides. Minors are listed and do not block. The reviewer grades each
finding: it is major when the code would have to be restructured later to match the example
or rule, or when it copies a pattern the examples replace. Everything else is minor.

## Failure modes

- **A brief that carries a mistake.** A wrong rule in the brief is copied into every
  commit. Check the brief against the profile's gates before dispatch.
- **"Tests pass" with no failing run.** A test never seen failing may test nothing.
- **A stalled background run.** Stop the worker, then check for leftover processes.
- **A report read in part.** It is the only thing that comes back. Read it whole, and
  ask again rather than infer.
