---
name: ticket-review
description: >-
  Have a ticket read for sense by an outside reviewer before it is marked ready, and keep
  the verdict on the ticket. Use when the user says any of: "review this ticket", "get an
  outside review of this ticket", "has this ticket been reviewed", "run the review batch",
  "review the waiting tickets", or before applying the refined or ready-for-an-agent label
  to a ticket that has passed the spec gate.
argument-hint: the ticket, or "batch"
---

# Reviewing a ticket

The spec gate checks shape, not sense. A ticket can pass it and still send a builder the
wrong way: a claim the code does not bear out, a step that cannot be done, work put in the
wrong place. This skill has a reader who has not seen the conversation look for those, and
it records what the reader found on the ticket.

## The order

The order is: spec gate, then outside review, then the labels.

A pass is enough for both the refined label and the ready for an agent label, and the
operator is not asked for either. A ticket that gives the operator a part, listed under
`## Operator actions`, still needs the operator's approval for its labels, as it does today.

## The loop

1. Run the spec gate on the body in ticket mode, and fix every refusal.
2. Start a new reviewer for this round. It is the `auditor` role, which is read-only, with a
   strong model named in the call, because the role inherits its model. It gets the ticket
   and the repository, never the conversation. Brief it as below.
3. Read its report. A report with no verdict, or a comment with no hash, counts as not
   reviewed, never as a pass.
4. If a blocker or a major is left, the ticket's own session fixes the ticket. Then start a
   new reviewer for the next round, and it re-reads the whole ticket.
5. Repeat until no blocker or major is left. Minors are listed and do not block.

A fix that would change the exit criteria becomes its own ticket. The ticket's session picks
the smallest fix for each finding, and cutting is a valid fix.

Rounds are counted from round one. When round four fails, the loop goes on and the operator
is not involved. When round five still fails, it goes to the operator.

## The reviewer's brief

Give the reviewer:

- The ticket, and the repository to read it against. Nothing from the conversation.
- What is already decided in the ticket. The brief lists what is already decided, so it is
  not argued again.
- The question: could a builder build this without asking, and get the right thing?
- Two things to check beyond that. The work lands in the right component, and it follows
  the repository's pattern. Needless complexity is a finding.
- How to grade a finding. A blocker stops the build. A major would make the builder build
  the wrong thing. A minor would not change what is built.

Tell it the rules for what it writes:

- Every finding quotes the line and says what a builder would get wrong. A finding without
  both is not counted.
- The reviewer names gaps and does not design. The auditor role asks for a proposed fix, and
  this review does not want a proposed fix.
- It ends with a verdict: ready, or not ready. "Ready, no findings" is a good result, and
  the brief says so.

The reviewer can run nothing, so it cannot compute the hash or post a comment. The session
or the batch does both.

## The verdict comment

Post the result as a comment on the ticket holding the verdict, the round, the findings and
the SHA-256 of the body that was read.

Take the hash over the UTF-8 text of the body, with line endings made LF and every
whitespace character at the very end removed, the last newline included. A review is
current when that hash matches the body now.

A review counts only for the exact text it read. Any later edit needs a new review. A ticket is reviewed once per text.

## The labels

A ticket carries the ready for an agent label only while its last review is current and
passed.

The label comes off when a review finds a blocker or a major, and when the body is edited.
Whoever ran the review, or made the edit, takes it off and says why on the ticket.

The one exception is a ticket labelled before this skill existed: it keeps the label until
its first review or its next edit.

## When it goes to the operator

Send the ticket to the operator when:

- the same problem returns in a later round,
- the reviewer and the session disagree, or
- round five still fails.

The ticket stays unlabelled meanwhile. After the operator has ruled on an escalation, the
count starts again at round one. So does it after an edit to a ticket that had passed.

## The batch

Reviews run as one daily batch. A ticket needed the same day is reviewed at once.

The queue is every open, unblocked ticket whose body passes the spec gate in ticket mode with
the class `gated` and that has no current review. Those without the ready for an agent label
come first. Passing the gate is what puts a ticket in the queue: no label marks it as
waiting. The queue leaves out a ticket that has an `## Operator actions` section, since that
one already reaches a person.

Within each group in the queue, the oldest waiting ticket goes first, which is the lowest
issue number.

The batch reviews each ticket by the loop above, reports, adds both labels to a ticket that
passes and takes the ready for an agent label off one that fails. It never edits a ticket's
body. The state is the comment on the ticket, so a batch that stops halfway loses nothing.

An empty queue is reported as "nothing to review".

### The batch's limits

The time, the daily cap and the usage level that ends the day's batch early are the
profile's, named in its own rules.

- A profile that does not name both a time and a cap has no batch, and each ticket is
  reviewed when its session asks.
- One that names no usage level runs the batch to its cap.
- At the cap exactly, no further review starts.
- Reaching that level ends the day's batch, and so does a usage reading that cannot be made.
  The batch says which.
- An unreadable usage level or tracker ends that day's batch before its next review, and is
  reported. It never reads as "nothing to review".

## Failure modes

- **Counting a finding with no quoted line.** It is a guess, and a builder cannot act on it.
- **Treating a stale review as a pass.** Compare the hash with the body now.
- **Fixing in the reviewer's words.** The session picks the fix, and cutting is allowed.
