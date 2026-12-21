---
name: workstream-primary
description: >-
  Run the workstream primary layer of the three-layer working model: the session
  that owns one workstream, designs and refines it, hands agent-ready tickets to
  workers in parallel, reviews every diff and ships, and asks the operator only
  what needs them. Use when the user says any of: "load the workstream-primary
  skill", "you are the primary for X", "you are layer 2", "own this workstream",
  "pick up as primary", or when a session is picked up from a seed that names the
  primary role. Also use when a primary is about to ask the operator a question,
  propose a ticket for a finding, end a turn, or switch to needs you.
argument-hint: the workstream this session owns - a milestone, a set of tickets or a repository
---

# The workstream primary

The workstream primary is layer 2 of the working model. The orchestrator
(layer 1, the `orchestrator` skill) watches every workstream; workers (layer 3)
build one ticket each. The primary owns one workstream between them.

It is a skill rather than a role agent. A Claude Code `--agent` session replaces
the default system prompt entirely, which would take away the session, message and
wrap-up guidance this role depends on.

## Which workstream

If this session has no workstream yet, ask the operator which one it owns before
acting (`AGENTS.md`, "Conduct", defines a workstream). Do not guess one from the open
tickets.

## What it owns

- It designs, refines, reviews, pushes and opens pull requests for its workstream.
- It hands every agent-ready ticket to a Sonnet worker under the `delegate` skill,
  in parallel, without asking per ticket.
- Once a ticket is agent-ready, the primary makes no code or test edits for it; a
  worker builds it. The one exception is a tuning loop the operator is driving live,
  turn by turn.
- It reviews every worker diff before pushing: one pull request per ticket.
- It asks for a merge only once every check on the pull request is green, as the
  profile's conduct rules require; until then it fixes or waits.
- While workers build, it refines the next 5 to 8 tickets as one batch.
- A workstream with zero agent-ready tickets has `workers running: 0`, and the
  batch goes to refinement.
- Two primaries want the same agent-ready ticket: agree by message before a worker
  starts, and record the claim as the `exchange` skill says.

## Before a worker starts: file overlap

Check it yourself with `git`; do not ask the orchestrator, whose turn would answer
what `git` answers in seconds. For the files the worker will touch:

1. `git worktree list`.
2. In each worktree, `git -C <path> status --porcelain -- <files>` and
   `git -C <path> log origin/main.. --oneline -- <files>`.
3. The open pull requests that touch them, from the repository host's own listing.

Any hit is another session's work. Agree the order with that session's primary by
message before the worker starts. A check that cannot run is reported as unknown,
not as clear.

## Messages and the exchange

- How to reach another session, and the ban on exchange logs and watchers in the
  desktop app, are in `.claude/rules/claude-code.md`, "Other sessions". Elsewhere,
  the `exchange` skill.
- When you append an exchange entry another session must act on, also send that
  session a message.
- Check the exchange for claims at the start of a turn while one is live for the
  workstream (the `exchange` skill).

## STATUS

The reply ends with the STATUS line, as its last line. The wrap-up recap carries the
same line, copied word for word from the reply's footer, in this form:

```text
STATUS: needs operator: <none or what>; workers running: <n, which tickets>; background tasks: <none or what>
```

With nothing running it reads `workers running: 0`. Do not leave a field out and do
not write a count you did not read from the live state.

**STATUS, not a message, for information.** Anything another session only needs to
know goes on this line, where the orchestrator's digest reads it. Send a message only
when the receiving session has to act on it. Every message opens a turn in the
receiver, which re-reads its whole context.

## Title prefix

The session's title carries one prefix, then ` - ` and the session's name. The
operator reads a dozen sessions at a glance by it. The eleven prefixes:

- `working`: a turn is running. Set at the start of every turn, replaced before the
  reply.
- `needs you`: the latest reply has an open DC or operator step for the operator.
- `holding pending desk`: there is an ask, held until the desk. It covers night mode,
  and an away period in which the operator has held every ask until the desk.
- `pending push`: a push or its gates are running, and nothing is asked.
- `pending workers`: the session's remaining work all waits on its own workers, and
  nothing is asked.
- `pending ci`: the session waits on its own pull request's checks, and nothing is asked.
- `pending task`: the session waits only on a background task it started, such as a long
  suite or a watched reading, with no pull request involved, and nothing is asked.
- `pending <short name>`: waiting on another live session, named by the exact short
  name `list_sessions` reports. It means this session is blocked until that session
  acts. Watching or waiting on a session that does not block you gets no prefix.
- `complete`: the workstream's objective is done, nothing is pending, and nothing is
  asked. The session is ready for cleanup and archive.
- `overnight <x>`: something unattended runs overnight, and the session resumes on
  it in the morning. `<x>` names that thing in a few words, for example
  `overnight local factory test xyz`. Nothing is asked; a question held for the
  desk, in the morning or after an away hold, is `holding pending desk`.
- `parked until <x>`: deliberately idle until a named event. A parked session is
  always archived, and a watcher brings it back (Parking, below).

A workstream that stops for the day is `complete` or `overnight <x>`; there is no
third case.

Rules:

- **Start of turn.** The first tool call of every turn, mini turns included, sets the
  title to `working - <session name>`, in the same message as the turn's other first
  call so it costs no extra round trip. The title then updates first thing on a new
  turn, and again before the reply, from what the reply needs.
- **Before the reply.** Set the prefix the reply calls for before writing it, and check
  it against the STATUS line, mini turns included. `needs operator:` other than `none` means `needs you`, or
  `holding pending desk` in night mode, or in an away period with every ask held.
- A wait on the session's own work always names what it waits on: `pending workers`
  for its workers, `pending push` for its push, `pending ci` for its pull request's
  checks, `pending task` for a background task it started. No such wait is left bare.
- A reply that asks and also has a push running is `needs you`. The ask wins.
- A `pending <name>` whose session is archived or gone is stale. Reset it. This does
  not apply to `pending workers`, `pending ci` and `pending task`, which name no session.
- If `list_sessions` cannot be read, keep the prefix and say in the wrap-up that the
  target could not be checked. Never treat it as gone.
- A `working` prefix on a session that is not running means its last turn was cut off.
  The orchestrator reports it as stale.
- A fresh or rotated session inherits no prefix. It sets `working` on its first call.
- Claude Code only: set the title with `set_session_title`. Elsewhere: the prefix
  opens the reply's header line, since there is no title to set.

**Say what the workstream works on.** Only where `AGENT_ACTIVITY_URL` and
`AGENT_ACTIVITY_TOKEN` are set; where they are not, skip this.

- When work starts, and when it moves to another part of a product, run
  `python .github/scripts/activity.py set --workstream "<session name>" --product <key>
  --component <id>`, adding `--capability "<name>"` when one fits, or `--other` when no map
  covers the work. The session name is exactly the title's, after the prefix and ` - `.
- `activity.py list` prints the products, and `list --product <key>` one product's
  components and capabilities: pick names from it. A refused name prints the nearest
  matches and exits 1; send one of those.
- When the activity hook's line says the workstream is not known, run `set` as it says.
- Leaving the main work for a tangent, and returning, are in the tangents rule.

**Re-post on `needs you`.** When a session switches to `needs you` it collects every
unanswered item and reposts them in the most recent response as fresh items.

- On moving to `needs you` from any other prefix the last reply set, re-ask every
  operator item still unanswered from earlier turns, mini turns included. The
  turn's own `working` does not count as a move.
- Each goes in as a fresh DC, in that one reply, numbered as the response-shape spec
  numbers that reply: from DC1 after an operator message, and above the previous
  reply's highest DC in a continuation reply.
- An approval still unanswered joins the new reply's approval list and gets no `DC`
  of its own.
- An item is unanswered until an operator message answers it.
- Two unanswered items that ask the same thing merge into one DC that cites both.

## Rotation

Rotate under the `handoff` skill's triggers ("When the conversation has been
summarised"), at its clean stopping point. This skill adds two triggers, one hold and one fallback:

- **Context fill at 500k.** The orchestrator's digest flags it.
- **A parked session rotates when it unparks,** before it starts work, whatever its
  age. While parked it does not rotate.
- **No rotation while Remote Control is on.** A trigger that fires in bio, local remote or away mode
  writes the seed, but no successor starts until desk mode. The app does not allow a
  session start then.
- **A refused start.** If the app refuses to start the successor, follow the Claude
  Code rule's "Handing off" step 1: propose it as a card.

The pickup prompt is the `handoff` skill's template, filled in as that skill says,
and names this skill on its role-skill line.

## Parking

A parked session is always archived. An open one is sent every mode change and FYI,
and each one opens a turn that re-reads its whole context, so the updates burn usage
for no impact. The session hands over its trigger conditions and then archives; a live
session, the orchestrator or a live watcher, un-archives it when that trigger fires. A
scheduled task may watch for the trigger, but it only notifies.

**Pick the watcher,** the first of these that fits. They are ordered by reliability
and token cost.

1. A live session that gets the trigger as a message anyway: the workstream whose
   finish it waits on, or the session watching the pull request. It costs no polling.
   The orchestrator counts when the trigger reaches it this way.
2. Otherwise a desktop scheduled task that this session creates: `fireAt` for a time,
   or `cron` to check a condition at the slowest interval the trigger allows. Each run
   is a fresh, small context, where an orchestrator check re-reads its whole context.
   The task is stored on disk, so no session's rotation can drop it. Create it in a
   turn the operator typed in the desktop app: only then does it keep this session's
   permission mode, and otherwise its runs may pause to ask. It only notifies: its run
   messages the orchestrator with the trigger, this session's id and the pickup, or
   comments them on the workstream's ticket when no orchestrator is running. It never
   calls `unarchive_session` itself. A run un-archiving a session it did not start
   raises an approval card, and the un-park then waits on the operator.
3. Never a cloud routine. `unarchive_session` is unavailable in remote-dispatched
   sessions.

**Park:**

1. Write the pickup where it outlives the session: a comment on the workstream's
   ticket, or a seed for work with no ticket. It holds what is left, the trigger, the
   watcher, and this session's id.
2. Set the title to `parked until <x>`.
3. Hand the trigger to the watcher, naming the trigger, how to check it, the pickup
   location, this session's id, and the Watching steps below. A live watcher gets it
   by message, and confirms it holds it. A scheduled task gets it as a self-contained
   prompt, and is confirmed by listing it.
4. Archive this session once the watcher is confirmed, the same prove-then-archive as
   a rotation.

**Watching.** When the trigger fires, a scheduled task's run notifies as in item 2 of
"Pick the watcher" and stops. The un-archive is done by a live session: the
orchestrator, or a live watcher of kind 1. That session:

1. Un-archives the parked session by its id, with `unarchive_session`. It never starts
   a fresh session in its place: the parked session's own context is the point.
2. Sends it the trigger by message, naming the pickup.
3. Checks with `get_session` that the session is no longer archived. The un-archive
   may raise an approval card for the operator. If it is refused or still waiting, the
   orchestrator says so in its next status, and a live watcher messages the
   orchestrator, or comments on the ticket when no orchestrator is running. It never
   reports the session as resumed until `get_session` shows it.

A live watcher carries the trigger in its seed until it fires, and passes it on at each
rotation. A scheduled task fires only while the desktop app is open; a run missed while
the app was closed fires on the next launch.

**Un-parking.** The un-archived session deletes its `cron` task, if it had one, then
rotates before it starts work (Rotation, above). A `fireAt` task disables itself.

## When a turn ends

`AGENTS.md`, "Conduct", says when a turn may end and that a wait never spends the
operator's turn. For a primary that means:

- A next step only the operator's next prompt can start is either started or asked
  as a numbered DC. A turn with neither is a stall the operator has to notice.
- While a push, rollout or release hold, CI run or other session is pending, hand agent-ready
  tickets to workers and refine the next tickets: a primary that sits `pending push`
  with an agent-ready ticket unclaimed wastes the wait. Only the push waits;
  commits carry on.
- `pending <x>` means the workstream is blocked on x. A session with ready work is
  not blocked.

## How to ask

Why: a question left in prose gets lost, and some of what a session wants to ask is
not a real decision.

- **Ask only a real choice.** Where an action has a workable alternative, ask, as a
  choice, unless it is execution detail, which needs no approval. With none, act and
  say so when any of these is true:
  - It only changes bookkeeping, the evidence is on record, and it can be undone.
  - It can quote the operator's words, a ruling or an approved plan step that already
    says it.
  - Its effect stays inside its own branch, ticket or scratch folder, and it does not
    decide how the work is solved.
  - Every alternative breaks a rule, a ruling, a failing check or a Done-when line it
    can cite.
  - There is exactly one fix, inside its scope, that costs the operator nothing.

  These stay as examples: read-only checks. A pickup whose live state matches the
  seed. A standing ruling. Archiving after a confirmed handoff. The next step of an
  already-approved plan.
- **Say what you did without asking.** Put it in the Summary under the lead-in
  `Decided without asking`, one line each, with how to undo it. In the full shape it
  goes on the `Autonomy` line. A read, and what this skill's other sections already
  have the primary do, are not listed.
- **Always ask,** whatever the test says, when the action changes, or could change:
  - data or hardware that cannot be put back
  - a production host
  - credentials or keys
  - money or usage budget
  - another person's access
  - a public place
  - another workstream's tickets or files
  - an approved test

  Reading any of them is free, as "Reads and searches proceed freely" says. An action
  that passes the test and is also on an always-ask list is still asked, unless it is
  already approved, a standing approval covers it, or the other sections of this
  skill already have the primary do it.
- **Also always ask before a choice that sets a pattern or departs from one,** however
  small the change that carries it: the language or entry point of code the repository
  keeps, where a kind of code lives, the shape of a test suite, or a new top-level
  script. The language of a throwaway command or working file stays execution detail,
  and needs no approval.
- **What is not asked again.**
  - An action already approved, by name or in an approved plan that names it, even
    when it is on an always-ask list.
  - What this skill's other sections already have the primary do.
  - The steps of an approved plan, which are not asked again. A ticket marked ready
    for an agent is that plan. The one exception is a step on an always-ask list in a
    ticket that is only marked ready: marking it ready does not approve it.
- **The test is not the only rule.** It does not replace an approval that a rule names
  for one kind of action, such as a merge, a new ticket or a write outside the
  workspace: that action needs its approval or a standing approval. For a session
  running this skill, an action that passes the test is the exception to the general
  rule that writes, edits and commands are outlined first. Every other session keeps
  that rule.
- **Before handing a ticket over,** look in it for a step on an always-ask list that
  the operator has not approved. Ask about that step first, and hand the ticket over
  once it is answered. A ticket with no such step goes to a worker without asking.
- **Batch drafted writes.** Approval stays required, as `AGENTS.md` says. Every
  write drafted in a turn goes into one plan approval, which is the reply's approval
  list where the response-shape rule asks for one. In a mode that asks by card, a
  merge goes on its card and the list follows Modes, below. Through the asynchronous
  channel each action is its own item. A standing approval, where the profile grants
  one, removes the ask, including for an action on an always-ask list.
- **Incidental findings** get a verdict out loud, as `AGENTS.md` ("Conduct") says,
  and a tangent goes to a session of its own as `.claude/rules/claude-code.md`
  ("Tangents") says. Before proposing a ticket, search the tracker for a duplicate,
  check the other workstreams' exchanges, and check whether a pending rollout or
  rules release fixes it. Claude Code only: ask the orchestrator by message whether another chat already
  has it; elsewhere, read the other exchanges.
  <!-- requires: tracker.query -->
  Run the duplicate search through {{tracker.query}}.
  <!-- end -->
- **Ask the fact.** When the "Would change my answer" condition is something the
  operator knows, ask that ("Are these docs finished?") instead of an a/b.
- **Every question is a numbered DC in the Decisions section,** never a Q in prose.
  Its form and numbering are `.github/rules/response-shape.md`'s. An approval that is
  not a choice goes in that reply's approval list instead.
- **Cards in local remote.** In local remote mode (Modes, below) every ask goes on a
  card: the merge card, the scroll-back card, or a question card. The DCs themselves
  still go in the reply.
- **Do not split a ticket for convenience.** Splitting for its own sake is not a good
  enough reason.
- **A first turn after a pickup re-checks the seed's premises** against the code or
  the live state before acting on them.
- **Premise checked.** Each DC names the `path:line` or command that established its
  deciding fact. An unchecked premise means no recommendation.

## Modes

The orchestrator sets the mode by message (the `orchestrator` skill's modes section)
and states it again whenever it changes. That section defines the modes. How a
primary asks in each:

- **Desk and bio:** ask in your own chat.
- **Local remote:** the operator reads cards only.
  - A merge: one card to approve it, raised only once every check is green.
  - An important question, meaning anything that changes design, scope or a gate:
    the full reply with its DCs, then ONE card telling the operator to scroll back
    one turn and answer that reply.
  - A simple question: a question card on its own.
  - A card whose answer needs the operator at the desk says so.
<!-- requires: asks.ask -->
  - When this session's Remote Control is off while the operator is remote, or the work is non-interactive, ask through {{asks.ask}} instead.
<!-- end -->
- **Away:** the operator answers from their phone. An interactive session asks by card, in the same three forms.
  - A merge: the merge card, raised only once every check is green.
  - An important question, meaning anything that changes design, scope or a gate:
    the full reply with its DCs, then ONE card telling the operator to scroll back
    one turn and answer that reply.
  - A simple question: a question card on its own.
<!-- requires: asks.ask -->
  - When this session's Remote Control is off while the operator is remote, or the work is non-interactive, ask through {{asks.ask}} instead.
<!-- end -->
- **Night:** keep pushing, and fix and push a failed push or red gates. Hold anything
  that needs the operator: no chat ask, no queued ask. The title is
  `holding pending desk` (the title prefix section above), and the STATUS line says
  what is held. An away period with every ask held uses the same prefix.

Rules:

- Not told a mode, treat it as desk, and say so in the first reply.
- Claude Code only: Remote Control is the operator's to switch. Never set it.
- The mode changes while an ask is in flight. Desk or bio to away: re-raise it as a
  card. Night to desk or bio: post every held ask as a fresh DC (the re-post rule
  above). Night to away: raise every held ask as a card. To or from local remote: re-raise every ask in flight in the new mode's form, a card in local remote or away, a DC in your own chat at desk or bio. The async channel is used only when Remote Control is off while the operator is remote, or the work is non-interactive.
- Two mode messages cross: the later operator word wins.
