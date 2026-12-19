---
id: structure
tier: 2
scope: "*"
alwaysApply: false
description: >-
  Structure SPECIFICATION - how a program is divided into an orchestration file and
  components, when code becomes shared, what a design must say about the code a change
  lands in, and what to do when that code should move. Covers the test a structure must
  pass, what each kind of file holds, the spec's `## Structure` section, the two ways a
  move is landed, and what the rule leaves alone. The binding one-line principle is in
  prescriptions.md. Open this when designing or reviewing a change that adds behaviour to
  existing code, or when working in a file that keeps growing.
---

# Structure

A program that can only be reached by running all of it costs every change twice: its
tests start the whole program to check one decision, and its merges collide in the one
file everything lives in. The fault is not the size of a file. It is that nothing inside
can be run alone.

---

## The test

The test is whether each stage or decision can be run and tested alone, without starting
the whole program. A file that keeps growing is the sign to look, and never the test.
Cutting a long file into several that still only run together does not meet the rule.

There are three ways to fail it:

- A stage that is reachable only through the whole program.
- A decision buried in a long function, so that checking it means running everything
  around it.
- A suite that starts the program for every case.

---

## What each kind of file holds

- **An orchestration file** holds the arguments, the order of the steps and what happens
  when one fails, and nothing else.
- **A component** does one job. Its inputs are handed to it, and it runs alone.
- **A sub-component** is a part of one component's job that is large enough to test alone.
- **A shared component** is code a second component really uses, generic over what differs
  between its callers, inside one repository. Code becomes shared at the second real use,
  not before: until then it stays inside its component, and making it generic ahead of a
  second use is guessing at what will differ. Where code shared between repositories lives
  is the profile's to say.

---

## At design time

Read the code the change lands in before the design is settled. Then write the spec's
`## Structure` section, two lines:

- `Lands in:` names the component the new behaviour belongs to.
- `Moves:` names the existing code that moves, or reads `N/A:` and why.

For a one-line fix the honest answer is short, such as "N/A: the fix renames two
variables". The section is the record that the question was asked: a ticket where the
review found nothing to move then reads differently from one where nobody looked. The
spec gate requires the section in a ticket and checks it in a spec whenever it is present.

---

## When the review finds code that should move

The review compares the change with the repository's good examples, which a repository
names in `.github/good-examples`. There are two cases, and each owes something.

- **The move stays within files the feature already touches, and retires no test.** It goes
  inside the feature's own ticket, as its own first commit. That commit changes no
  behaviour.
- **Anything else.** The move is its own ticket, landed first. It changes no behaviour, and
  it carries a mapping from each retired test to its replacement, for the operator to
  approve. No test is dropped without the operator's word.

---

## Outside the rule

- Generated and vendored files.
- Data and configuration.
- A format that is one file by nature.
- A script that must ship as one file. It is built from components and generated, and the
  components are what the rule applies to.
- A file's header block does not count towards its size.

---

## What the rule does not ask

No sweep of existing files. A file is looked at when a ticket next lands in it.

The rule sets no limit on the size of a file or a function: a limit is met by cutting
files up and leaving the fault in place. It adds no mechanical check of the code or of the
run. That is decided later, against one finished restructure.
