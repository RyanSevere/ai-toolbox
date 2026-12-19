#!/usr/bin/env python3
################################################################################
# File: test_asking.py
# Path: {PROJECT_ROOT}/tests/test_asking.py
# Created by: Ryan Severe
# Created: 2026-12-18
# Last Updated: 2026-12-18
# Description: Asking only real choices. A decision that offers options needs a
#              workable alternative and a list of approvals that are not choices
#              takes their place; the workstream-primary skill gains a test for
#              what it may do without asking and two always-ask rules; the
#              prescriptions and the personal rule name a standing approval as a
#              form of explicit approval. Each pattern is short and scoped to its
#              section or bullet, so the writer of the text is free to word it.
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


from __future__ import annotations

import contextlib
import io
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "responses"))

import shape  # noqa: E402

SPEC = ROOT / "rules" / "spec-response-shape.md"
PRIMARY = ROOT / "skills" / "workstream-primary" / "procedure.md"
PRESCRIPTIONS = ROOT / "rules" / "prescriptions.md"
PERSONAL = ROOT / "rules" / "spec-personal.md"

EXERCISES = [
    "rules/spec-response-shape.md",
    "skills/workstream-primary/**",
    "rules/prescriptions.md",
    "rules/spec-personal.md",
    "responses/**",
]


def squash(text: str) -> str:
    return " ".join(text.split())


def raw_cut(path: Path, start: str, stop: str) -> str:
    """The raw text from the first line matching `start` up to the next match of `stop`
    after that line, or fail loudly naming the marker."""
    text = path.read_text(encoding="utf-8")
    begin = re.search(start, text, re.MULTILINE)
    if begin is None:
        raise AssertionError(f"{path.name}: no text matching {start!r}")
    first_line_end = text.find("\n", begin.end())
    first_line_end = len(text) if first_line_end < 0 else first_line_end
    end = re.search(stop, text[first_line_end:], re.MULTILINE)
    if end is None:
        raise AssertionError(f"{path.name}: no end marker {stop!r} after {start!r}")
    return text[begin.start():first_line_end + end.start()]


def cut(path: Path, start: str, stop: str) -> str:
    """`raw_cut`, squashed and lower-cased, so patterns below are short and lower case."""
    return squash(raw_cut(path, start, stop)).casefold()


def bullet(path: Path, start: str) -> str:
    """A top-level bullet from the line matching `start` to the next top-level bullet,
    heading, comment marker or rule."""
    return cut(path, start, r"^(- |#|<!--|---)")


# Scopes in the response-shape rule.
def condensed(name: str) -> str:
    return bullet(SPEC, rf"^- \*\*`## {re.escape(name)}`\*\*")


DECISIONS = condensed("Decisions and clarifications")
SUMMARY = condensed("Summary")
CAME_UP = condensed("Came up while doing it")
RULE_10 = cut(SPEC, r"^10\. \*\*Every question attaches", r"^11\. \*\*")
RULE_10_CONDENSED = cut(SPEC, r"^ +\*\*In the condensed shape the same rule holds", r"^11\. \*\*")
RULE_16 = cut(SPEC, r"^16\. \*\*Anything re-surfaced", r"^---")
PREFIX_ROW = cut(SPEC, r"^ +\| `DC1`, `DC2` \|", r"\n")
PLANNING_DC = cut(SPEC, r"^### 5\. Decisions and clarifications", r"^### 6\. ")
EXECUTION_ASKED = cut(SPEC, r"^### 1\. Asked, done, result", r"^### 2\. ")
EXECUTION_CAME_UP = cut(SPEC, r"^### 4\. Came up while doing it", r"^### 5\. ")
MIXED = cut(SPEC, r"^## Mixed", r"^### Rejected")
FULL_ON_DEMAND = cut(SPEC, r"^### The full shape, on demand", r"^### Inferring")
ARIA = cut(SPEC, r'^## "aria"', r"^## Planning block")
SCRIPT_CHECK = cut(
    SPEC,
    r"^- Whether a reply proposes a state change the operator has not approved",
    r"^- Whether each result",
)

# Scopes in the workstream-primary skill.
HOW_TO_ASK = cut(PRIMARY, r"^## How to ask", r"^## Modes")
REPOST = cut(PRIMARY, r"^\*\*Re-post on `needs you`\.\*\*", r"^## Rotation")
OWNS = cut(PRIMARY, r"^## What it owns", r"^## Before a worker starts")
BATCH_RAW = raw_cut(PRIMARY, r"^- \*\*Batch drafted writes", r"^- \*\*Incidental findings")
BATCH = squash(BATCH_RAW).casefold()

# Scopes in the prescriptions and the personal rule.
APPROVAL_LINE = bullet(PRESCRIPTIONS, r"^- Approval is explicit")
READS_LINE = bullet(PRESCRIPTIONS, r"^- Reads and searches proceed freely")
EXECUTION_DETAIL_LINE = bullet(PRESCRIPTIONS, r"^- Name an approach decision")
PLAN_LINE = bullet(PRESCRIPTIONS, r"^- Plan, get approval, then implement")
GREEN_LINE = bullet(PRESCRIPTIONS, r"^- Never ask the operator to approve, review for merge")
PERSONAL_DISCIPLINE = (r"^## Execution discipline", r"^### Approach and execution")
PERSONAL_READS = bullet(PERSONAL, r"^- \*\*Reads and searches proceed freely")
PERSONAL_APPROVAL = bullet(PERSONAL, r"^- \*\*Approval is explicit")
PERSONAL_ROW = cut(PERSONAL, r"^\| \*\*How it is executed\*\*", r"\n")


class Cases(unittest.TestCase):
    def check(self, text: str, table: list[tuple[str, str]]) -> None:
        """Each (label, pattern) of the table must match `text`; a miss names the label."""
        for label, pattern in table:
            with self.subTest(rule=label):
                self.assertIsNotNone(re.search(pattern, text), f"missing: {label}")


class DecisionsInTheResponseShape(Cases):
    def test_a_dc_that_offers_options_needs_a_workable_alternative(self):
        """Intent: the ticket's Decided section, first ruling - a `DC` that offers options
        is for a choice, and the session names the option it did not recommend that a
        reasonable operator could pick."""
        self.check(DECISIONS, [
            ("a workable alternative", r"workable alternative"),
            ("a reasonable operator could pick it",
             r"reasonable operator|could (reasonably )?pick"),
        ])

    def test_what_is_not_a_workable_alternative(self):
        """Intent: the ticket's Decided section, second ruling - hold, do nothing, leave
        it broken, do it by hand, an option that breaks a rule, and an option already
        settled against by the operator's words, a ruling or an approved plan."""
        self.check(DECISIONS, [
            ("hold", r"\bhold\b"),
            ("do nothing", r"do nothing"),
            ("leave it broken", r"leav\w* it broken"),
            ("you do it by hand", r"by hand"),
            ("an option that breaks a rule", r"breaks? a rule"),
            ("an option already settled against", r"settled"),
        ])

    def test_a_dc_whose_other_options_are_all_not_alternatives_is_not_asked_as_a_choice(self):
        """Intent: the ticket's Edge cases, Boundary values - one workable alternative is
        enough to ask, and with none there is no choice to ask."""
        self.check(DECISIONS, [
            ("no workable alternative", r"no workable alternative"),
            ("so no choice", r"no choice|not (asked )?as a choice|not a choice"),
        ])

    def test_a_question_of_fact_or_meaning_needs_no_alternative(self):
        """Intent: the ticket's Decided section, third ruling - a `DC` that asks a fact
        only the operator knows, or what they meant, needs no alternative and stays as
        it is."""
        self.check(DECISIONS, [
            ("a fact or what was meant needs no alternative",
             r"(fact|meant|meaning)[^.]{0,160}alternative"),
            ("it stays as it is", r"stays as it is|as it is today|unchanged|still stands?"),
        ])

    def test_an_action_with_no_alternative_goes_in_the_list_or_is_done_and_reported(self):
        """Intent: the ticket's Decided section, fourth ruling - with no workable
        alternative, an always-ask or rule-named action goes in the one approval list,
        any other is acted on and reported in the Summary, the rest follows outlining
        first."""
        self.check(DECISIONS, [
            ("an always-ask action goes in the approval list",
             r"always.ask[^.]{0,200}approval list|approval list[^.]{0,200}always.ask"),
            ("so does one a rule names as needing approval",
             r"(named|names|name)[^.]{0,60}(needs?|needing|requires?|requiring) "
             r"(the operator's )?approval"),
            ("any other the session acts on and reports in the Summary",
             r"\bacts?\b[^.]{0,200}summary"),
            ("anything else follows outlining first", r"outlin"),
        ])

    def test_whether_to_act_is_the_sessions_own_rules_to_settle(self):
        """Intent: the ticket's Touches, response-shape rule - the bullet says whether to
        act is the session's own rules' to settle, and grants nothing itself."""
        self.check(DECISIONS, [
            ("grants nothing", r"grants? nothing"),
            ("the session's own rules settle it", r"own rules"),
        ])

    def test_the_approval_list_is_one_dc_in_a_fixed_shape(self):
        """Intent: the ticket's Decided section, approval list - one `DC` holding every
        action that needs approval, each on its own numbered line with its target and
        what it changes, then "Approve all" marked recommended and "Approve only the
        numbers you name"."""
        self.check(DECISIONS, [
            ("one DC holds the list", r"(one|a single) `dc`"),
            ("each action on its own numbered line", r"numbered line|own line"),
            ("with its target and what it changes", r"target[^.]{0,60}chang"),
            ("the premise line names what was checked for each", r"premise[^.]{0,100}each"),
            ("option a is Approve all, recommended", r"approve all[^.]{0,40}\(recommended\)"),
            ("option b is Approve only the numbers you name", r"approve only[^.]{0,60}numbers?"),
        ])

    def test_the_approval_list_needs_no_workable_alternative(self):
        """Intent: the ticket's Decided section, approval list - it needs no workable
        alternative."""
        self.check(DECISIONS, [
            ("the list is exempt",
             r"approval list.{0,400}needs? no (workable )?alternative"),
        ])

    def test_an_action_whose_premise_is_unchecked_is_not_in_the_list(self):
        """Intent: the ticket's Decided section, approval list - an action whose premise is
        unchecked is not in the list, and the session asks the missing fact instead (the
        rule that an unchecked premise asks the fact already stands, and is guarded)."""
        self.check(DECISIONS, [
            ("not in the list",
             r"unchecked[^.]{0,100}(not (in|on) the list|left out|kept out|out of the list)"
             r"|not (in|on) the list[^.]{0,120}unchecked"),
            ("and the missing fact is asked instead",
             r"(not (in|on) the list|left out|kept out)[^.]{0,160}asks?[^.]{0,40}fact"),
        ])

    def test_a_number_the_operator_leaves_out_is_declined_and_not_asked_again(self):
        """Intent: the ticket's Decided section, approval list - a number left out is
        declined: not done and not asked again unless something about it changes."""
        self.check(DECISIONS, [
            ("declined", r"declined"),
            ("not done", r"not done"),
            ("not asked again unless something changes",
             r"not asked again[^.]{0,80}(unless|until)|unless something[^.]{0,60}chang"),
        ])

    def test_the_approval_list_counts_as_the_printed_plan_in_the_condensed_shape(self):
        """Intent: the ticket's Decided section, approval list - a list written that way
        counts as the printed plan, in the condensed shape too."""
        self.check(DECISIONS, [
            ("counts as the printed plan", r"printed plan"),
        ])

    def test_an_approval_a_finding_raises_goes_in_the_list_not_a_nested_question(self):
        """Intent: the ticket's Decided section - an approval that a finding raises goes
        in the list, and the finding says so in place of a nested question."""
        self.check(DECISIONS, [
            ("a finding's approval goes in the list", r"finding[^.]{0,120}list"),
            ("in place of a nested question",
             r"in place of a nested|instead of a nested|not a nested|rather than a nested"
             r"|no nested question"),
        ])

    def test_where_a_mode_asks_by_card_a_merge_has_its_own_dc_not_a_line_in_the_list(self):
        """Intent: the ticket's Decided section - where a mode asks by card, a merge goes
        on the merge card and has its own `DC` in the reply, not a line in the list, and
        the list follows the Modes rules."""
        self.check(DECISIONS, [
            ("a merge goes on the merge card", r"merge card"),
            ("a merge has its own DC", r"merge[^.]{0,200}own `dc`|own `dc`[^.]{0,200}merge"),
            ("the list follows Modes", r"modes"),
        ])

    def test_a_merges_own_dc_takes_the_list_form_with_one_action(self):
        """Intent: the ticket's review notes, first minor - a merge's own `DC` takes the
        approval list's form with one action in it, is exempt from the workable
        alternative in the same way, and counts as the printed plan in the same way."""
        self.check(DECISIONS, [
            ("the list's form with one action", r"merge.{0,200}(one|single) action"),
            ("exempt from the workable alternative",
             r"merge.{0,300}(exempt|no workable alternative|needs? no (workable )?alternative"
             r"|same way)"),
            ("counts as the printed plan", r"merge.{0,400}printed plan"),
        ])

    def test_the_prefix_table_row_for_dc_names_the_approval_list(self):
        """Intent: the ticket's review notes, last minor - the `DC` row of the prefix table
        also names the approval list."""
        self.check(PREFIX_ROW, [("the DC row names the list", r"approval list")])

    def test_the_planning_blocks_decisions_section_points_at_the_condensed_bullet(self):
        """Intent: the ticket's Touches, response-shape rule - the planning block's
        "Decisions and clarifications" section points at the condensed bullet, so both
        shapes follow it."""
        self.check(PLANNING_DC, [
            ("points at the condensed bullet",
             r"condensed (shape|bullet|decisions)|bullet (in|of) the condensed"),
        ])

    def test_in_a_reply_with_both_blocks_the_list_sits_in_the_execution_block(self):
        """Intent: the ticket's Touches, response-shape rule - in a reply with both blocks,
        the list sits in the execution block."""
        self.check(MIXED, [
            ("the list sits in the execution block",
             r"approval list.{0,250}execution block|execution block.{0,250}approval list"),
        ])

    def test_the_places_a_question_may_go_name_the_approval_list(self):
        """Intent: the ticket's Touches, response-shape rule - rule 10 on a question's
        place, rule 16 on re-surfaced items, and the came-up items name the list as the
        place for an approval."""
        came_up = " ".join([RULE_10_CONDENSED, CAME_UP, EXECUTION_CAME_UP])
        self.check_each([
            ("rule 10, a question's place", RULE_10),
            ("rule 16, re-surfaced items", RULE_16),
            ("the came-up items", came_up),
        ], r"approval list")

    def check_each(self, scopes: list[tuple[str, str]], pattern: str) -> None:
        for label, text in scopes:
            with self.subTest(scope=label):
                self.assertIsNotNone(re.search(pattern, text), f"missing in: {label}")

    def test_the_list_counts_as_the_printed_plan_where_the_full_shape_is_owed(self):
        """Intent: the ticket's Touches, response-shape rule - "The full shape, on demand",
        "aria" and the line in "What a script can and cannot check" on owing the full shape
        each say the list counts as the printed plan."""
        self.check_each([
            ("the full shape, on demand", FULL_ON_DEMAND),
            ("aria", ARIA),
            ("what a script can and cannot check", SCRIPT_CHECK),
        ], r"approval list")

    def test_the_autonomy_line_names_the_test_and_a_standing_approval(self):
        """Intent: the ticket's Touches, response-shape rule - the `Autonomy` line names
        the test and a standing approval."""
        self.check(EXECUTION_ASKED, [
            ("the test", r"\btest\b"),
            ("a standing approval", r"standing approval"),
        ])


class DecidedWithoutAsking(Cases):
    def test_the_summary_gains_a_decided_without_asking_lead_in_with_an_undo_each(self):
        """Intent: the ticket's Decided section - what was done without asking goes in the
        Summary under the lead-in "Decided without asking", one line each, with how to
        undo it."""
        self.check(SUMMARY, [
            ("the lead-in", r"decided without asking"),
            ("one line each", r"one line (each|per)"),
            ("how to undo it", r"undo"),
        ])

    def test_decided_without_asking_lists_neither_a_read_nor_an_approved_plans_step(self):
        """Intent: the ticket's review notes, second minor - the lead-in does not list a
        step of a plan the operator approved, and a read is not listed there either."""
        self.check(SUMMARY, [
            ("not a step of an approved plan", r"approved plan|plan[^.]{0,30}approved"),
            ("not a read", r"\breads?\b"),
        ])

    def test_the_skill_names_the_decided_without_asking_lead_in(self):
        """Intent: the ticket's Done when, second line - the skill states the "Decided
        without asking" lead-in."""
        self.check(HOW_TO_ASK, [("the lead-in", r"decided without asking")])


class TheTestInTheSkill(Cases):
    def test_bookkeeping_that_is_on_record_and_can_be_undone_is_done_without_asking(self):
        """Intent: the ticket's Decided section, first of the five tests - it only changes
        bookkeeping, the evidence is on record, and it can be undone."""
        self.check(HOW_TO_ASK, [
            ("only changes bookkeeping", r"bookkeeping"),
            ("the evidence is on record", r"evidence[^.]{0,60}(on record|recorded)"),
            ("it can be undone", r"undone|undo"),
        ])

    def test_an_action_the_operators_words_a_ruling_or_an_approved_step_already_says(self):
        """Intent: the ticket's Decided section, second of the five tests - it can quote
        the operator's words, a ruling or an approved plan step that already says it."""
        self.check(HOW_TO_ASK, [
            ("it can quote", r"quote[^.]{0,100}(words|ruling|plan)"),
            ("an approved plan step", r"approved plan step|plan step"),
        ])

    def test_an_effect_inside_its_own_branch_ticket_or_scratch_that_decides_nothing(self):
        """Intent: the ticket's Decided section, third of the five tests - its effect stays
        inside its own branch, ticket or scratch folder, and it does not decide how the
        work is solved."""
        self.check(HOW_TO_ASK, [
            ("inside its own branch, ticket or scratch folder",
             r"own branch.{0,40}ticket.{0,40}scratch"),
            ("it does not decide how the work is solved",
             r"how the work is solved|(not|n't) decide[^.]{0,60}(solved|approach)"),
        ])

    def test_every_alternative_breaking_a_citable_rule_leaves_nothing_to_ask(self):
        """Intent: the ticket's Decided section, fourth of the five tests - every
        alternative breaks a rule, a ruling, a failing check or a Done-when line it can
        cite."""
        self.check(HOW_TO_ASK, [
            ("every alternative breaks", r"every alternative[^.]{0,60}break"),
            ("a failing check or a Done-when line", r"failing check|done.when"),
            ("which it can cite", r"cite"),
        ])

    def test_exactly_one_fix_inside_scope_that_costs_nothing_is_done_without_asking(self):
        """Intent: the ticket's Decided section, fifth of the five tests - there is exactly
        one fix, inside its scope, that costs the operator nothing."""
        self.check(HOW_TO_ASK, [
            ("exactly one fix", r"exactly one fix"),
            ("inside its scope", r"inside its scope|within its scope"),
            ("it costs the operator nothing", r"costs? the operator nothing|no cost"),
        ])

    def test_where_a_workable_alternative_exists_the_session_asks_unless_execution_detail(self):
        """Intent: the ticket's Decided section - for an action with a workable alternative
        the session asks, as a choice, unless it is execution detail, which still needs no
        approval."""
        self.check(HOW_TO_ASK, [
            ("it asks as a choice where one exists",
             r"workable alternative[^.]{0,200}\bask"),
            ("execution detail still needs no approval",
             r"execution detail[^.]{0,100}(no approval|not asked|no ask)"),
        ])

    def test_the_test_does_not_replace_an_approval_a_rule_names(self):
        """Intent: the ticket's Decided section - the test does not replace an approval
        that a rule names for one kind of action, which needs its approval or a standing
        approval."""
        self.check(HOW_TO_ASK, [
            ("a rule-named approval stays",
             r"approval[^.]{0,80}\bnames?\b|\bnames?\b[^.]{0,80}approval"),
        ])

    def test_the_primary_may_act_on_a_passing_action_without_outlining_it_first(self):
        """Intent: the ticket's Decided section - for a session running the
        `workstream-primary` skill, an action that passes the test is the exception to
        the general rule that writes are outlined first."""
        self.check(HOW_TO_ASK, [("the exception to outlining first", r"outlin")])

    def test_the_five_examples_stay_under_the_test(self):
        """Intent: the ticket's Verify section - the five examples in the skill must stay;
        a guard that passes before the change."""
        self.check(HOW_TO_ASK, [
            ("read-only checks", r"read-only checks"),
            ("a pickup whose live state matches the seed", r"live state matches the seed"),
            ("a standing ruling", r"standing ruling"),
            ("archiving after a confirmed handoff", r"archiving after a confirmed handoff"),
            ("the next step of an already-approved plan", r"already-approved plan"),
        ])


class AlwaysAsk(Cases):
    def test_an_action_that_changes_one_of_the_named_things_is_always_asked(self):
        """Intent: the ticket's Decided section - whatever the test says, the session
        always asks when the action changes, or could change, data or hardware that
        cannot be put back, a production host, credentials or keys, money or usage
        budget, another person's access, a public place, another workstream's tickets or
        files, or an approved test."""
        self.check(HOW_TO_ASK, [
            ("always asks", r"always asks?"),
            ("or could change", r"could change"),
            ("data or hardware that cannot be put back", r"put back"),
            ("a production host", r"production host"),
            ("credentials", r"credentials"),
            ("keys", r"\bkeys\b"),
            ("money", r"money"),
            ("usage budget", r"usage budget|usage"),
            ("another person's access", r"another person's access|someone else's access"),
            ("a public place", r"public place|public"),
            ("another workstream's tickets or files", r"another workstream"),
            ("an approved test", r"approved test"),
        ])

    def test_reading_any_of_them_stays_free(self):
        """Intent: the ticket's Decided section and Done when - reading any of them stays
        free, as "Reads and searches proceed freely" says."""
        self.check(HOW_TO_ASK, [("reading is free", r"read\w*[^.]{0,100}\bfree")])

    def test_a_choice_that_sets_or_departs_from_a_pattern_is_always_asked(self):
        """Intent: the ticket's Decided section - it also always asks before a choice that
        sets a pattern or departs from one, however small the change: the language or
        entry point of code the repository keeps, where a kind of code lives, the shape of
        a test suite, or a new top-level script."""
        self.check(HOW_TO_ASK, [
            ("sets a pattern or departs from one", r"sets? a pattern|departs? from"),
            ("however small the change", r"however small"),
            ("the language or entry point of code the repository keeps", r"entry point"),
            ("where a kind of code lives", r"kind of code|code lives"),
            ("the shape of a test suite", r"test suite"),
            ("a new top-level script", r"top-level script"),
        ])

    def test_the_language_of_a_throwaway_command_stays_execution_detail(self):
        """Intent: the ticket's Decided section - the language of a throwaway command or
        working file stays execution detail and needs no approval."""
        self.check(HOW_TO_ASK, [
            ("a throwaway language is execution detail",
             r"throwaway.{0,150}execution detail|execution detail.{0,150}throwaway"),
        ])

    def test_what_is_not_asked_again(self):
        """Intent: the ticket's Touches, skill - the first bullet names what is not asked
        again: an approved action, what the skill already gives the primary, and the steps
        of an approved plan, with the exception for a ticket only marked ready."""
        self.check(HOW_TO_ASK, [
            ("an action already approved, by name",
             r"already approved[^.]{0,80}(by name|names it)|approved[^.]{0,40}by name"),
            ("what the skill's other sections give the primary",
             r"other sections|already (has|have|gives?)[^.]{0,60}primary"),
            ("the steps of an approved plan", r"steps?[^.]{0,80}(not asked|no ask)"),
            ("except a ticket only marked ready", r"only marked ready"),
        ])

    def test_an_always_ask_action_that_passes_the_test_is_still_asked_with_three_exceptions(self):
        """Intent: the ticket's review notes, third minor - an always-ask action that
        passes the test is still asked, unless it is already approved, a standing approval
        covers it, or the skill's other sections already have the primary do it."""
        self.check(HOW_TO_ASK, [
            ("still asked",
             r"(passes?|passing)[^.]{0,120}always.ask[^.]{0,120}\bask"
             r"|always.ask[^.]{0,120}(passes?|passing)[^.]{0,120}\bask"),
            ("unless already approved", r"already approved"),
            ("or a standing approval covers it", r"standing approval"),
            ("or the skill's other sections give it", r"other sections"),
        ])

    def test_a_ready_ticket_with_an_always_ask_step_is_asked_before_the_handover(self):
        """Intent: the ticket's Decided section - before handing a ticket over, the primary
        looks in it for an always-ask step the operator has not approved, asks about it
        first, and hands the ticket over once it is answered."""
        self.check(HOW_TO_ASK, [
            ("it looks for the step before handing the ticket over",
             r"before hand\w*[^.]{0,200}always.ask|always.ask[^.]{0,200}before hand\w*"),
            ("it asks first and hands over once answered",
             r"once (it is |that is )?answered|after (it is |that is )?answered"),
        ])

    def test_a_ticket_with_no_always_ask_step_goes_to_a_worker_without_asking(self):
        """Intent: the ticket's Decided section - a ticket with no such step goes to a
        worker without asking."""
        self.check(HOW_TO_ASK, [
            ("no such step, no ask", r"worker without asking|without asking[^.]{0,60}worker"),
        ])


class StandingApprovalInTheSkill(Cases):
    def test_an_unanswered_approval_joins_the_new_replys_list_and_gets_no_dc(self):
        """Intent: the ticket's Touches, skill - one line in the re-post rule: an approval
        still unanswered joins the new reply's list and gets no `DC` of its own."""
        self.check(REPOST, [
            ("it joins the new reply's list", r"approval[^.]{0,120}list"),
            ("and gets no DC of its own", r"no `dc` of its own|own `dc`"),
        ])

    def test_batch_drafted_writes_names_the_list_the_cards_and_the_asynchronous_channel(self):
        """Intent: the ticket's Touches, skill - "Batch drafted writes" names the approval
        list, its cards and the asynchronous channel."""
        self.check(BATCH, [
            ("the approval list", r"approval list"),
            ("its cards", r"\bcards?\b"),
            ("the asynchronous channel", r"async\w*"),
        ])

    def test_batch_drafted_writes_names_the_asynchronous_channel_in_plain_words(self):
        """Intent: the ticket's Touches, skill - the asynchronous channel is named in plain
        words, with no capability block."""
        self.check(BATCH, [("the asynchronous channel is named", r"async\w*")])
        for marker in ("requires:", "{{"):
            with self.subTest(marker=marker):
                self.assertNotIn(marker, BATCH_RAW)

    def test_a_standing_approval_removes_the_ask_even_on_an_always_ask_list(self):
        """Intent: the ticket's Touches, skill - "Batch drafted writes" says a standing
        approval removes the ask, including for an action on an always-ask list."""
        self.check(BATCH, [
            ("a standing approval removes the ask",
             r"standing approval.{0,250}always.ask|always.ask.{0,250}standing approval"),
        ])

    def test_the_skill_still_asks_for_a_merge_only_once_every_check_is_green(self):
        """Intent: the ticket's Verify section - the green-before-ask rule for a merge
        must stay; a guard that passes before the change."""
        self.check(OWNS, [("a merge only once every check is green",
                           r"merge only once every check on the pull request is green")])


class PrescriptionsAndPersonalRule(Cases):
    def test_approval_is_explicit_names_a_standing_approval_as_a_third_form(self):
        """Intent: the ticket's Done when, third line - the prescriptions name a standing
        approval as a form of explicit approval, and that a profile may grant one."""
        self.check(APPROVAL_LINE, [
            ("a standing approval", r"standing approval"),
            ("a profile's own rules grant it", r"profile[^.]{0,200}standing approval"
                                               r"|standing approval[^.]{0,200}profile"),
        ])

    def test_a_grant_with_no_condition_or_an_unmet_or_unreadable_one_means_ask(self):
        """Intent: the ticket's Done when, third line - a grant with no conditions, or with
        one unmet or unreadable, means ask."""
        self.check(APPROVAL_LINE, [
            ("no conditions", r"no conditions?"),
            ("an unmet condition", r"unmet|not met"),
            ("an unreadable condition", r"unreadable|cannot be read|can't be read|not read"),
            ("means ask", r"\bask\b"),
        ])

    def test_reads_and_searches_proceed_freely_names_the_one_exception(self):
        """Intent: the ticket's Done when, third line - the prescriptions name the one
        exception to outlining first."""
        self.check(READS_LINE, [("the exception", r"workstream.primary|exception")])

    def test_execution_detail_keeps_which_language_for_throwaway_work_only(self):
        """Intent: the ticket's Done when, third line - the prescriptions keep "which
        language" as execution detail for throwaway work only."""
        self.check(EXECUTION_DETAIL_LINE, [
            ("language is execution detail only when throwaway",
             r"language.{0,120}throwaway|throwaway.{0,120}language"),
        ])

    def test_the_personal_rules_reads_bullet_names_the_one_exception(self):
        """Intent: the ticket's Touches, personal rule - the matching bullet in "Execution
        discipline" names the exception to outlining first."""
        self.check(PERSONAL_READS, [("the exception", r"workstream.primary|exception")])

    def test_the_personal_rules_approval_bullet_names_a_standing_approval(self):
        """Intent: the ticket's Touches, personal rule - the matching bullet in "Execution
        discipline" names a standing approval as a form of explicit approval."""
        self.check(PERSONAL_APPROVAL, [("a standing approval", r"standing approval")])

    def test_the_how_it_is_executed_row_keeps_the_language_for_throwaway_work_only(self):
        """Intent: the ticket's Touches, personal rule - the "How it is executed" row says
        the same as the prescriptions: the language is execution detail for throwaway
        work only."""
        self.check(PERSONAL_ROW, [("throwaway work", r"throwaway")])

    def test_reads_and_searches_proceed_freely_and_the_general_rule_to_outline_stays(self):
        """Intent: the ticket's Verify section - "Reads and searches proceed freely" and the
        outline-first rule must stay in both rules; a guard that passes before the change."""
        self.check(READS_LINE, [
            ("prescriptions: reads proceed freely", r"reads and searches proceed freely"),
            ("prescriptions: writes are outlined first", r"outlined first"),
        ])
        self.check(PERSONAL_READS, [
            ("personal rule: reads proceed freely", r"reads and searches proceed freely"),
        ])
        self.check(cut(PERSONAL, r"^- \*\*Writes, edits, and commands get outlined first",
                       r"^- \*\*"), [
            ("personal rule: writes are outlined first", r"outlined first"),
        ])

    def test_plan_get_approval_then_implement_stays(self):
        """Intent: the ticket's Verify section - the plan rule must stay; a guard that
        passes before the change."""
        self.check(PLAN_LINE, [("the plan rule", r"plan, get approval, then implement")])

    def test_the_green_checks_before_a_merge_is_asked_rule_stays(self):
        """Intent: the ticket's Verify section - the rule on green checks before a merge is
        asked must stay; a guard that passes before the change."""
        self.check(GREEN_LINE, [
            ("never ask while a check is red or pending", r"red or pending"),
        ])

    def test_the_rules_that_define_a_dc_and_ask_a_fact_for_an_unchecked_premise_stay(self):
        """Intent: the ticket's Decided section, third ruling - the rules that define a
        `DC`, that send an ambiguous request there, and that ask a fact in place of an
        unchecked recommendation all stand; a guard that passes before the change."""
        self.check(DECISIONS, [
            ("a use case line", r"`use case:`"),
            ("exactly one recommended option", r"exactly one\s+option `\(recommended\)`"),
            ("an unchecked premise asks the fact", r"asks the fact"),
        ])
        self.check(PLANNING_DC, [
            ("ambiguity lands here as a clarification",
             r"ambiguity in the request lands here as a clarification"),
        ])


APPROVAL_LIST_REPLY = """Mode: Execution
Needs from you: 1 decision
Changed: nothing

## Summary

**Done.** The branch merged: `git status -sb` printed "## main...origin/main".

**Decided without asking.** Closed example-2, whose bookkeeping record was on file. Undo it by reopening the ticket.

## Decisions and clarifications

- DC1 Approve these two actions
  - Use case: each action below changes something and has no alternative to choose between
    1. Close example-3: sets its status to closed, premise checked with `git log -1`
    2. Delete the merged branch example-branch: removes it from the remote
  - Options:
    - a. Approve all (recommended)
    - b. Approve only the numbers you name
  - Recommendation: (a), because both actions follow from the merge you approved
  - Would change my answer: example-3 turning out to have an open follow-up
  - Premise checked: `git log -1` on example-3 shows the merge landed

## Recommended next

None.

## Came up while doing it

None.
"""

APPROVAL_LIST_WITHOUT_A_RECOMMENDATION = APPROVAL_LIST_REPLY.replace(
    "a. Approve all (recommended)", "a. Approve all")


def graded(reply: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = shape.grade("sample reply", reply)
    return code, out.getvalue()


class TheCheckerAcceptsTheApprovalList(unittest.TestCase):
    def test_an_approval_list_written_as_the_rule_describes_passes_the_checker(self):
        """Intent: the ticket's Done when, fourth line - an approval list as the rule
        describes it passes the response checker with no change to it; a guard that passes
        before the change."""
        code, output = graded(APPROVAL_LIST_REPLY)
        self.assertEqual(code, 0, output)
        self.assertIn("shape=condensed", output)
        self.assertIn("Compliance: PASS", output)

    def test_an_approval_list_with_no_recommended_option_fails_the_checker(self):
        """Intent: the ticket's Done when, fourth line - the list keeps every line a `DC`
        has today, so one with no `(recommended)` mark still fails; a guard that passes
        before the change."""
        code, output = graded(APPROVAL_LIST_WITHOUT_A_RECOMMENDATION)
        self.assertEqual(code, 1, output)
        self.assertIn("marks 0 options recommended, exactly one is required", output)


if __name__ == "__main__":
    unittest.main()
