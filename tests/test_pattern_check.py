#!/usr/bin/env python3
################################################################################
# File: test_pattern_check.py
# Path: {PROJECT_ROOT}/tests/test_pattern_check.py
# Created by: Ryan Severe
# Created: 2026-12-18
# Last Updated: 2026-12-18
# Description: The code pattern check. The delegate skill's "Review before anything
#              ships" section gains a step where a fresh reviewer compares the
#              finished change with the repository's structure, methods and good
#              examples: who reviews, what they are handed, when the check runs and
#              when it is skipped, the examples file, the fallback with no list, the
#              parts of a finding and what a major finding does. The structure rule
#              names the examples file.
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

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROCEDURE = ROOT / "skills" / "delegate" / "procedure.md"
STRUCTURE = ROOT / "rules" / "spec-structure.md"

EXERCISES = ["skills/delegate/**", "rules/spec-structure.md"]

HEADING = "Review before anything ships"
EXAMPLES_PATH = ".github/good-examples"


def squash(text: str) -> str:
    return " ".join(text.split())


def review_section() -> str:
    """The squashed, lower-cased body of the review section, up to the next `## `
    heading. Patterns below are lower case and short, so the text's author is free to
    word each rule."""
    text = PROCEDURE.read_text(encoding="utf-8")
    match = re.search(rf"^## {re.escape(HEADING)}\s*$", text, re.MULTILINE)
    if match is None:
        raise AssertionError(f"{PROCEDURE.name}: no '## {HEADING}' section")
    body = re.split(r"^## ", text[match.end():], maxsplit=1, flags=re.MULTILINE)[0]
    return squash(body).casefold()


def window(text: str, pattern: str, width: int) -> str:
    """`width` characters of `text` from the first match of `pattern`; fail if none."""
    match = re.search(pattern, text)
    if match is None:
        raise AssertionError(f"no text matching {pattern!r} in the review section")
    return text[match.start():match.start() + width]


class Cases(unittest.TestCase):
    def check(self, text: str, table: list[tuple[str, str]]) -> None:
        """Each (label, pattern) of the table must match `text`; a miss names the label."""
        for label, pattern in table:
            with self.subTest(rule=label):
                self.assertIsNotNone(re.search(pattern, text), f"missing: {label}")


class Reviewer(Cases):
    def test_a_fresh_auditor_with_a_strong_model_reviews_and_wrote_neither_change_nor_brief(self):
        """Intent: the ticket's Decided, first ruling - a fresh reviewer, the `auditor`
        role with a strong model named in the call, who wrote neither the change nor
        the brief."""
        self.check(review_section(), [
            ("a fresh reviewer", r"fresh.{0,30}reviewer"),
            ("the auditor role", r"`auditor`"),
            ("a strong model named in the call", r"strong\w* model"),
            ("did not write the change or the brief",
             r"(?:not|neither|nor|never).{0,80}\b(?:wrote|write|written|authored)\b"
             r".{0,80}\bbrief"),
        ])

    def test_the_check_comes_before_the_push_that_opens_the_pull_request(self):
        """Intent: the ticket's Decided, first ruling - before the push that opens the
        pull request, and so before a merge is asked for."""
        self.check(review_section(), [
            ("before the push that opens the pull request",
             r"before.{0,60}\bpush(?:ing)?\b.{0,60}pull request"),
            ("so before a merge is asked for",
             r"merge.{0,40}\basked\b|\basked\b.{0,40}merge"),
        ])

    def test_the_step_follows_the_main_sessions_own_reading_of_the_diff(self):
        """Intent: the ticket's Decided, third ruling - the step comes after the main
        session's own reading of the diff, in the review section."""
        text = review_section()
        reading = text.find("read the diff")
        step = text.find("`auditor`")
        self.assertGreaterEqual(step, 0, "missing: the reviewer step")
        self.assertGreater(reading, -1, "the existing 'read the diff' line is gone")
        self.assertGreater(step, reading, "the reviewer step sits before the main "
                                           "session's own reading")

    def test_the_reviewer_is_handed_the_diff_worktree_ticket_examples_and_structure_rule(self):
        """Intent: the ticket's Decided, second ruling - the reviewer can run nothing, so
        the main session hands it the whole diff against the base branch written to a
        file, the worktree's path, the ticket, the examples file and the structure
        rule."""
        self.check(review_section(), [
            ("the reviewer can run nothing",
             r"runs? nothing|cannot run|can't run|not run anything|can run nothing"),
            ("the whole diff against the base branch",
             r"\b(?:whole|entire|full|complete)\b.{0,20}\bdiff\b.{0,60}\bbase\b"),
            ("the diff written to a file", r"\bdiff\b.{0,60}\bfile\b"),
            ("the path of the worktree",
             r"\bworktree\b.{0,30}\bpath\b|\bpath\b.{0,30}\bworktree\b"),
            ("the ticket",
             r"\b(?:hand|handed|hands|give|gives|given|pass|passes|passed)\b"
             r".{0,400}\bticket\b"),
            ("the examples file", r"\bexamples file\b|good-examples"),
            ("the structure rule", r"\bstructure rule\b"),
        ])

    def test_the_hand_over_says_why_the_check_ran_with_the_commits_that_show_growth(self):
        """Intent: the ticket's Decided, second ruling - the main session also says why
        the check ran, with the commits that show the growth when that is the reason."""
        self.check(review_section(), [
            ("why the check ran",
             r"\bwhy\b.{0,40}\b(?:check|review)\b.{0,10}\bran\b|\bwhy the (?:check|review)\b"),
            ("the commits that show the growth",
             r"\bcommits?\b.{0,100}\b(?:growth|growing|grew|grow)\b"
             r"|\b(?:growth|growing)\b.{0,100}\bcommits?\b"),
        ])

    def test_the_conversation_is_not_handed_over(self):
        """Intent: the ticket's Decided, second ruling - the main session does not hand
        over the conversation."""
        self.assertRegex(review_section(),
                         r"\b(?:not|never|nor|without)\b.{0,40}\bconversation\b")

    def test_the_reviewer_does_not_judge_the_tickets_design(self):
        """Intent: the ticket's Decided, last ruling - the reviewer does not judge the
        ticket's design, which was settled before the build."""
        self.check(review_section(), [
            ("does not judge the design",
             r"(?:not|never)\b.{0,30}\b(?:judge|review|reopen|question|assess|revisit)\b"
             r".{0,40}\bdesign\b"),
            ("the design was settled before the build",
             r"\bsettled\b|\bdecided\b|before the build"),
        ])

    def test_one_review_covers_the_whole_change(self):
        """Intent: the ticket's Edge cases, duplicates and ordering - one review covers
        the whole change, however many of its files keep growing."""
        self.check(review_section(), [
            ("one review of the whole change",
             r"\b(?:one|single|a single)\b.{0,15}\breview\b.{0,60}\b(?:whole|entire|all)\b"),
            ("however many files grow",
             r"however many|regardless of how many|no matter how many|\bper file\b"),
        ])

    def test_an_edited_change_is_reviewed_again_only_when_the_edit_adds_behaviour(self):
        """Intent: the ticket's Edge cases, state across runs - a change edited after
        the review is reviewed again only when the edit adds behaviour."""
        self.check(review_section(), [
            ("a change edited after the review", r"after the review"),
            ("reviewed again", r"\breviewed again\b|\bagain\b|re-?review|second review"),
            ("only when the edit adds behaviour",
             r"\bonly\b.{0,60}\badds?\b.{0,10}behaviou?r"
             r"|\badds?\b.{0,10}behaviou?r.{0,50}\bonly\b"),
        ])


class WhenItRuns(Cases):
    def test_it_runs_when_the_change_adds_behaviour_and_not_for_a_rename_move_comment_document_or_test(self):
        """Intent: the ticket's Decided, fourth ruling - it runs when the change adds
        behaviour; a rename, a move, a comment, a document or a test on its own does
        not."""
        text = review_section()
        passage = window(text, r"adds? (?:new )?behaviou?r", 400)
        self.check(passage, [
            (f"{word} alone does not trigger it", rf"\b{word}") for word in
            ("rename", "move", "comment", "document", "test")
        ])
        self.assertRegex(passage, r"\bon its own\b|\balone\b|\bonly\b")

    def test_it_runs_when_a_touched_file_keeps_growing_over_the_last_three_commits(self):
        """Intent: the ticket's Decided, fourth ruling - a file the change touches keeps
        growing: the change makes it longer, and so did each of the last three commits
        to that file on the base branch."""
        self.check(review_section(), [
            ("a touched file keeps growing", r"keeps? growing|keep growing|\bgrowing\b"),
            ("the change makes it longer", r"\blonger\b"),
            ("each of the last three commits",
             r"(?:last|latest|previous|recent) (?:three|3) commits?"),
            ("on the base branch", r"commits?.{0,60}\bbase\b|\bbase\b.{0,60}commits?"),
        ])

    def test_a_file_with_fewer_than_three_commits_does_not_count(self):
        """Intent: the ticket's Decided, fourth ruling - a file with fewer than three
        commits does not count."""
        self.check(review_section(), [
            ("fewer than three commits", r"(?:fewer|less) than (?:three|3)"),
            ("does not count", r"\b(?:not|never|nor)\b.{0,20}\bcount|\bignored\b|\bskipped\b"),
        ])

    def test_exactly_three_growing_commits_counts_and_two_do_not(self):
        """Intent: the ticket's Edge cases, boundary values - exactly three growing
        commits on the base counts as growing; two do not."""
        self.check(review_section(), [
            ("exactly three counts", r"exactly (?:three|3)"),
            ("two do not", r"\b(?:two|2)\b.{0,60}\bnot\b|(?:fewer|less) than (?:three|3)"),
        ])

    def test_a_history_that_cannot_be_read_counts_as_growing(self):
        """Intent: the ticket's Edge cases, a failed dependency or lookup - a history
        that cannot be read counts as growing, so the check runs rather than being
        skipped."""
        self.check(review_section(), [
            ("the history cannot be read",
             r"\bhistory\b.{0,80}\b(?:cannot|can't|can not|unreadable|not be read|fails"
             r"|failed|unavailable|unable)\b"
             r"|\b(?:cannot|can't|unable to) read\b.{0,40}\bhistory\b"),
            ("it counts as growing, so the check runs",
             r"\bas growing\b|rather than (?:being )?skipp|\bgrowing\b.{0,60}\bruns?\b"),
        ])


class ExamplesFile(Cases):
    def test_the_good_examples_file_has_its_path_and_a_line_per_example_with_comments(self):
        """Intent: the ticket's Decided, fifth ruling - the examples file is
        `.github/good-examples`, one line per example as `path: what it shows`, with
        `#` for a comment."""
        text = review_section()
        self.assertIn(EXAMPLES_PATH, text)
        self.check(text, [
            ("the line format", r"path\s*:\s*what it shows"),
            ("one line per example",
             r"one line per example|one example per line|each line.{0,30}example"),
            ("# marks a comment",
             r"#.{0,40}\bcomment|\bcomment.{0,40}#"),
        ])

    def test_a_session_proposes_three_to_five_examples_the_operator_approves_and_later_changes_use_a_pull_request(self):
        """Intent: the ticket's Decided, sixth ruling - a session proposes three to five
        examples and the operator approves them; later changes to the file go through a
        pull request; the delegate skill says so beside the file's format."""
        text = review_section()
        beside = window(text, r"path\s*:\s*what it shows", 900)
        around = text[max(0, text.find(beside) - 900):text.find(beside) + len(beside)]
        self.check(around, [
            ("three to five examples",
             r"(?:three|3)(?: to |\s?-\s?|\u2013)(?:five|5)\b.{0,40}\bexamples?"),
            ("the operator approves them",
             r"\boperator\b.{0,40}\bapprov|\bapproved by the operator"),
            ("later changes go through a pull request",
             r"changes? to (?:the|that) file.{0,60}pull request"
             r"|edits? to (?:the|that) file.{0,60}pull request"
             r"|\b(?:later|further)\b.{0,60}\bpull request"),
        ])

    def test_with_no_examples_file_or_an_empty_one_the_structure_rule_alone_is_used_and_the_report_says_so(self):
        """Intent: the ticket's Decided, seventh ruling and Edge cases, empty or missing
        - with no examples file, or an empty one, the reviewer checks against the
        structure rule only and its report says the list is missing."""
        self.check(review_section(), [
            ("no file", r"(?:no|missing|absent|without)\b.{0,30}\bexamples? file\b"
                        r"|no such file|file is missing"),
            ("or an empty one", r"\bempty\b"),
            ("against the structure rule only",
             r"structure rule only|only (?:against )?the structure rule"
             r"|structure rule alone"),
            ("the report says the list is missing",
             r"\b(?:report|reports|reported|says|said|states?)\b.{0,100}\b(?:list|file)\b"
             r".{0,20}\b(?:missing|absent|empty)"),
        ])

    def test_an_example_whose_path_no_longer_exists_is_reported_and_the_others_still_used(self):
        """Intent: the ticket's Decided, seventh ruling - an example whose path no
        longer exists is reported, and the others are still used."""
        self.check(review_section(), [
            ("a path that no longer exists",
             r"no longer exists?|does not exist|doesn't exist|\bgone\b"),
            ("reported", r"\breported\b|\breports?\b"),
            ("the others still used",
             r"\b(?:others|rest|remaining)\b.{0,40}\bused\b|still used"),
        ])

    def test_a_line_with_no_colon_that_is_not_blank_or_a_comment_is_reported_and_skipped(self):
        """Intent: the ticket's Edge cases, malformed or wrong type - a line in the
        examples file that is neither blank nor a comment and has no colon is reported
        and skipped."""
        self.check(review_section(), [
            ("a line with no colon", r"\bno colon\b|without a colon|lacks? a colon"),
            ("it is skipped", r"\bskipp\w+|\bignored\b"),
            ("blank lines and comments are exempt", r"\bblank\b"),
        ])

    def test_with_neither_an_examples_file_nor_a_structure_rule_the_check_is_not_done(self):
        """Intent: the settled review notes - with neither an examples file nor a
        rendered structure rule there is nothing to compare against; the check is
        reported as not done, never as a pass."""
        self.check(review_section(), [
            ("neither file nor rule",
             r"\bneither\b.{0,80}\bnor\b|\bno examples?\b.{0,80}\b(?:and|nor|or)\b.{0,60}"
             r"\bstructure rule\b"),
            ("reported as not done", r"\bnot done\b|\bnot run\b|\bnot performed\b"),
            ("never as a pass",
             r"\bnever\b.{0,30}\bpass\b|\bnot (?:as )?a pass\b|\bnot reported as (?:a )?pass"),
        ])


class Findings(Cases):
    def test_a_finding_quotes_the_new_code_names_the_example_or_rule_and_says_the_cost(self):
        """Intent: the ticket's Decided, eighth ruling - a finding quotes the new code,
        names the example or rule it departs from, and says what that costs; one
        without all three is not counted."""
        passage = window(review_section(), r"\bfinding", 600)
        self.check(passage, [
            ("quotes the new code", r"\bquotes?\b.{0,40}\bcode\b"),
            ("names the example or rule", r"\bnames?\b.{0,40}\b(?:example|rule)\b"),
            ("says what it costs", r"\bcosts?\b"),
            ("one without all three is not counted",
             r"\bnot counted\b|\b(?:does not|doesn't|do not) count\b|\bdiscarded\b"
             r"|\bdropped\b|\bignored\b"),
        ])

    def test_no_findings_is_a_good_result(self):
        """Intent: the ticket's Decided, eighth ruling - "No findings" is a good
        result."""
        self.check(review_section(), [
            ("no findings", r"\bno findings\b"),
            ("is a good result", r"\bgood result\b|\bacceptable\b|\bvalid result\b"
                                 r"|\bnot a failure\b|\bsuccess\b"),
        ])

    def test_a_major_finding_is_fixed_before_the_merge_is_asked_for(self):
        """Intent: the ticket's Decided, ninth ruling - a major finding is fixed before
        the merge is asked for."""
        passage = window(review_section(), r"\bmajor\b", 400)
        self.check(passage, [
            ("fixed", r"\bfix\w*\b"),
            ("before the merge is asked for", r"before .{0,60}\bmerge\b"),
        ])

    def test_a_disagreement_between_builder_and_reviewer_goes_to_the_operator_with_both_sides(self):
        """Intent: the ticket's Decided, ninth ruling - when the builder's session
        disagrees with a major finding, it goes to the operator with both sides."""
        self.check(review_section(), [
            ("the builder disagrees", r"\bdisagree\w*\b"),
            ("it goes to the operator", r"\boperator\b"),
            ("with both sides", r"\bboth sides\b|\bboth views\b|\bboth positions\b"),
        ])

    def test_minors_are_listed_and_do_not_block(self):
        """Intent: the ticket's Decided, ninth ruling - minors are listed and do not
        block."""
        passage = window(review_section(), r"\bminors?\b", 300)
        self.check(passage, [
            ("listed", r"\blist\w*\b"),
            ("do not block", r"\b(?:do not|don't|does not|never|not)\b.{0,15}\bblock"),
        ])

    def test_the_reviewer_grades_a_finding_major_when_the_code_must_be_restructured_or_copies_a_replaced_pattern(self):
        """Intent: the settled review notes - a finding is major when the code would
        have to be restructured later to match the example or rule, or when it copies a
        pattern the examples replace; the reviewer grades it; everything else is
        minor."""
        self.check(review_section(), [
            ("restructured later", r"\brestructur\w+\b.{0,80}\blater\b"
                                   r"|\blater\b.{0,80}\brestructur\w+"),
            ("copies a pattern the examples replace",
             r"\bcopies\b.{0,30}\bpattern\b|\bpattern\b.{0,60}\b(?:replace|replaced|replaces)\b"),
            ("the reviewer grades it", r"\bgrades?\b|\bgraded\b"),
            ("everything else is minor",
             r"\beverything else\b.{0,30}\bminor|\bany other\b.{0,30}\bminor"
             r"|\botherwise\b.{0,30}\bminor"),
        ])


class StructureRule(unittest.TestCase):
    def test_the_structure_rule_names_where_a_repository_keeps_its_good_examples(self):
        """Intent: the ticket's Done when, second item - the structure rule names the
        examples file, in one sentence saying where a repository names its good
        examples."""
        text = squash(STRUCTURE.read_text(encoding="utf-8"))
        self.assertIn(EXAMPLES_PATH, text)
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if EXAMPLES_PATH in s]
        self.assertEqual(len(sentences), 1, sentences)
        self.assertRegex(sentences[0].casefold(), r"\bgood examples?\b|\bexamples?\b")


class Kept(unittest.TestCase):
    def test_the_existing_review_lines_are_still_there(self):
        """Characterisation: passes before the change, because the ticket adds a step
        and leaves the review lines as they are; it guards the rewrite against
        dropping any of them."""
        text = review_section()
        for line in (
            "the worker's report is a claim",
            "read the diff of the logic that matters",
            "names the repository must not carry",
            "check the merge against the current base",
            "spot-check the report's pointers",
            "name every deviation the worker reported",
            "only the main session pushes, opens the pull request",
        ):
            with self.subTest(line=line):
                self.assertIn(line, text)


if __name__ == "__main__":
    unittest.main()
