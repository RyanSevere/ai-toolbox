#!/usr/bin/env python3
################################################################################
# File: test_ticket_review.py
# Path: {PROJECT_ROOT}/tests/test_ticket_review.py
# Created by: Ryan Severe
# Created: 2026-12-18
# Last Updated: 2026-12-18
# Description: The ticket-review skill. It states each ruling of the outside review:
#              the order before the labels, a new read-only reviewer each round, the
#              finding rules, when a ticket goes to the operator, the review's
#              currency and hash, the label rules, and the daily batch. The spec
#              gate's procedure, the planning rule, the design-partner role and the
#              skills table each name it, and it renders the same for every profile.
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

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "ticket-review" / "procedure.md"

EXERCISES = ["skills/**", "rules/**", "agents/**"]

# The files that must name the skill, and the rule they carry it in.
NAMING = (
    ROOT / "skills" / "spec-gate" / "procedure.md",
    ROOT / "rules" / "spec-planning.md",
    ROOT / "agents" / "design-partner" / "definition.md",
    ROOT / "skills" / "README.md",
)


def squash(text: str) -> str:
    return " ".join(text.split())


def raw() -> str:
    """The skill's text, or a clear failure when the file is not there yet."""
    if not SKILL.is_file():
        raise AssertionError(f"{SKILL.relative_to(ROOT)} does not exist")
    return SKILL.read_text(encoding="utf-8")


def prose() -> str:
    """The skill's text on one line, lower case, so a pattern need not know the wrapping."""
    return squash(raw()).casefold()


class Skill(unittest.TestCase):
    def says(self, *patterns: str) -> None:
        """Every pattern matches somewhere in the skill, or the test names the missing one."""
        text = prose()
        for pattern in patterns:
            with self.subTest(pattern=pattern):
                self.assertRegex(text, pattern)


class Shape(Skill):
    def test_it_is_a_skill_with_a_name_and_literal_trigger_phrases(self):
        """Intent: the ticket's Touches - the description holds literal trigger phrases,
        such as "review this ticket" and "run the review batch"."""
        head = squash(raw().split("---", 2)[1]).casefold()
        for phrase in ("name: ticket-review", "review this ticket", "run the review batch"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, head)

    def test_it_has_no_sessions_key(self):
        """Intent: the ticket's Touches - no `sessions:` key, so it renders for
        interactive sessions only."""
        head = raw().split("---", 2)[1]
        self.assertNotRegex(head, r"(?m)^sessions\s*:")

    def test_it_uses_no_capability_placeholder_and_no_guarded_block(self):
        """Intent: the ticket's Decided - plain prose, no capability placeholder and no
        guarded block, so it renders the same for every profile."""
        text = raw()
        self.assertNotRegex(text, r"\{\{\s*\w+\.\w+\s*\}\}")
        self.assertNotIn("<!-- requires:", text)
        self.assertNotIn("<!-- mode:", text)
        self.assertNotIn("<!-- end -->", text)


class Naming(unittest.TestCase):
    def test_the_four_files_each_name_the_skill(self):
        """Intent: the ticket's Done when - the spec gate's procedure, the planning rule,
        the design-partner role and the skills table each name `ticket-review`."""
        for path in NAMING:
            with self.subTest(file=path.relative_to(ROOT).as_posix()):
                self.assertTrue("ticket-review" in path.read_text(encoding="utf-8"),
                                f"{path.relative_to(ROOT).as_posix()} does not name ticket-review")

    def test_the_spec_gate_says_tickets_labelled_earlier_keep_the_label_until_a_review(self):
        """Intent: the ticket's Touches - the spec gate's closing paragraph adds that a
        ticket marked ready before the review skill existed keeps the label until its
        first review or its next edit."""
        text = prose_of(NAMING[0])
        self.assertRegex(text, r"(first review.{0,60}next edit|next edit.{0,60}first review)")


def prose_of(path: Path) -> str:
    return squash(path.read_text(encoding="utf-8")).casefold()


class Order(Skill):
    def test_the_order_is_spec_gate_then_outside_review_then_labels(self):
        """Intent: the ticket's Decided, first ruling - spec gate, then outside review,
        then the labels."""
        self.says(r"spec gate.{0,150}(outside|independent)? ?review.{0,150}label")

    def test_a_pass_gives_both_labels_without_asking_the_operator(self):
        """Intent: the ticket's Decided, first ruling - a pass is enough for the refined
        label and the ready-for-an-agent label, and the operator is not asked for either."""
        self.says(r"refined", r"ready for an agent",
                  r"operator is not asked|without (asking|the operator)|no (operator )?approval"
                  r"|does not need the operator|need(s)? no (operator|approval)")

    def test_a_ticket_with_a_part_for_the_operator_still_needs_their_approval(self):
        """Intent: the ticket's Decided, first ruling - a ticket that gives the operator a
        part still needs their approval for its labels, as before."""
        self.says(r"(part|action)s? for the operator.{0,200}approv"
                  r"|operator.{0,80}(part|action).{0,200}approv")


class Reviewer(Skill):
    def test_each_round_is_a_new_read_only_auditor_with_a_named_strong_model(self):
        """Intent: the ticket's Decided, second ruling - each round is a new read-only
        reviewer, the `auditor` role, with a strong model named in the call because the
        role inherits its model."""
        self.says(r"new .{0,20}reviewer", r"read-only", r"`?auditor`?",
                  r"(strong|strongest|capable).{0,40}model|model.{0,60}(named|name)",
                  r"inherit")

    def test_the_reviewer_gets_the_ticket_and_the_repository_never_the_conversation(self):
        """Intent: the ticket's Decided, second ruling - it gets the ticket and the
        repository, never the conversation."""
        self.says(r"ticket and the repository",
                  r"never the conversation|not the conversation|without the conversation"
                  r"|conversation.{0,40}(never|not)")

    def test_the_reviewer_checks_the_right_component_and_the_repository_pattern(self):
        """Intent: the ticket's Decided - the reviewer checks that the work lands in the
        right component and follows the repository's pattern."""
        self.says(r"right component", r"pattern")


class Loop(Skill):
    def test_the_sessions_fixes_and_a_new_reviewer_rereads_the_whole_ticket(self):
        """Intent: the ticket's Decided, third ruling - the ticket's own session fixes, and a
        new reviewer then re-reads the whole ticket."""
        self.says(r"own session.{0,30}fix|session.{0,40}fixes", r"re-?reads? the whole ticket")

    def test_it_repeats_until_no_blocker_or_major_is_left(self):
        """Intent: the ticket's Decided, third ruling - repeats until no blocker or major
        is left."""
        self.says(r"until (no|there (is|are) no) .{0,20}blocker.{0,20}major")

    def test_minors_are_listed_and_do_not_block(self):
        """Intent: the ticket's Decided, third ruling - minors are listed and do not
        block."""
        self.says(r"minors?.{0,80}(do(es)? not|never|don't) block|(not|never) block.{0,60}minor",
                  r"minors?.{0,80}listed|listed.{0,60}minor")


class Findings(Skill):
    def test_a_finding_quotes_the_line_and_says_what_a_builder_would_get_wrong(self):
        """Intent: the ticket's Decided, fourth ruling - every finding quotes the line and
        says what a builder would get wrong."""
        self.says(r"quotes? the line", r"what a builder would get wrong")

    def test_a_finding_without_both_is_not_counted(self):
        """Intent: the ticket's Decided, fourth ruling - a finding without both is not
        counted."""
        self.says(r"(without|lacking|missing) (both|either).{0,80}(not|never) count"
                  r"|(not|never) counted?.{0,80}(without|lacking|missing) both"
                  r"|(without|lacking) both.{0,60}(is )?(not counted|ignored|dropped)")

    def test_the_reviewer_names_gaps_and_does_not_design_or_propose_a_fix(self):
        """Intent: the ticket's Decided, fifth ruling - the reviewer names gaps and does not
        design, and the brief says this review does not want a proposed fix."""
        self.says(r"names? gaps", r"(does not|do not|doesn't|not) design",
                  r"(does not|do not|doesn't) want (a|any) (proposed )?fix"
                  r"|(no|not) (a )?proposed fix|(not|never) propos\w+ (a )?fix"
                  r"|proposed fix.{0,120}(does not want|wants none|not wanted)"
                  r"|wants no proposed fix")

    def test_the_session_picks_the_smallest_fix_and_cutting_is_valid(self):
        """Intent: the ticket's Decided, fifth ruling - the ticket's session picks the
        smallest fix, and cutting is a valid fix."""
        self.says(r"smallest fix", r"cutting.{0,40}valid|valid.{0,40}cut")

    def test_needless_complexity_is_a_finding_and_no_findings_is_a_good_result(self):
        """Intent: the ticket's Decided, sixth ruling - needless complexity is a finding,
        "ready, no findings" is a good result, and the brief says so."""
        self.says(r"(needless|unneeded|unnecessary) complexity",
                  r"ready,? no findings", r"good result")

    def test_a_fix_that_would_change_the_exit_criteria_becomes_its_own_ticket(self):
        """Intent: the ticket's Decided, seventh ruling - a fix that would change the exit
        criteria becomes its own ticket."""
        self.says(r"exit criteria.{0,120}(own|separate|new) ticket"
                  r"|(own|separate|new) ticket.{0,120}exit criteria")

    def test_the_brief_lists_what_is_already_decided(self):
        """Intent: the ticket's Decided, eighth ruling - the brief lists what is already
        decided, so it is not argued again."""
        self.says(r"brief.{0,120}already decided|already decided.{0,120}brief",
                  r"(not|never) (be )?(argued|re-?opened|re-?argued)|argued again")


class Escalation(Skill):
    def test_it_goes_to_the_operator_in_three_cases(self):
        """Intent: the ticket's Decided, ninth ruling - it goes to the operator when the
        same problem returns, when the reviewer and the session disagree, or when round
        five still fails."""
        self.says(r"same problem (returns|comes back|recurs|again)",
                  r"(reviewer and the session|session and the reviewer) disagree",
                  r"round (five|5) still fails|round (five|5).{0,40}fail")

    def test_round_five_failing_escalates_and_round_four_does_not(self):
        """Intent: the ticket's Edge cases, boundary values - round five failing goes to
        the operator; round four failing does not."""
        self.says(r"round (four|4).{0,80}(does not|do not|not|no)",
                  r"round (five|5).{0,80}operator|operator.{0,80}round (five|5)")

    def test_the_ticket_stays_unlabelled_while_it_is_with_the_operator(self):
        """Intent: the ticket's Decided, ninth ruling - the ticket stays unlabelled
        meanwhile."""
        self.says(r"(stays|remains|is left|left) unlabell?ed|(no|without) (a )?label"
                  r"|(stays|remains) without (the|its|a) label")

    def test_the_count_starts_again_after_an_edit_and_after_the_operator_rules(self):
        """Intent: the ticket's Decided, ninth ruling - the count starts again at round one
        after an edit to a ticket that had passed, and after the operator has ruled on an
        escalation."""
        self.says(r"round one", r"edit.{0,80}(had )?passed", r"operator.{0,60}ruled|ruled on")


class Currency(Skill):
    def test_a_review_counts_only_for_the_exact_text_it_read(self):
        """Intent: the ticket's Decided, review currency - a review counts only for the
        exact text it read, and any later edit needs a new one."""
        self.says(r"exact text", r"(later )?edit.{0,60}(needs?|requires?) a new")

    def test_the_label_stays_only_while_the_last_review_is_current_and_passed(self):
        """Intent: the ticket's Decided, label rule - a ticket carries the
        ready-for-an-agent label only while its last review is current and passed."""
        self.says(r"only while.{0,80}(last )?review.{0,40}current.{0,40}passed"
                  r"|only while.{0,80}current and passed")

    def test_the_label_comes_off_on_a_blocker_a_major_or_an_edit(self):
        """Intent: the ticket's Decided, label rule - the label comes off when a review
        finds a blocker or a major, and when the body is edited."""
        self.says(r"(comes|taken|take[s]?) off.{0,100}blocker.{0,20}major",
                  r"(body is edited|edit(s|ed)? (to )?the body|edit of the body)")

    def test_whoever_ran_the_review_or_made_the_edit_takes_it_off_and_says_why(self):
        """Intent: the ticket's Decided, label rule - whoever ran the review, or made the
        edit, takes it off and says why on the ticket."""
        self.says(r"whoever ran the review", r"made the edit",
                  r"says? why|state[s]? why|gives? the reason")

    def test_a_ticket_labelled_before_the_skill_existed_keeps_the_label_until_a_review(self):
        """Intent: the ticket's Decided, label rule - the one exception is a ticket labelled
        before this skill existed: it keeps the label until its first review or its next
        edit."""
        self.says(r"before this skill existed",
                  r"keeps? the label until its first review or its next edit")


class Verdict(Skill):
    def test_the_comment_holds_the_verdict_the_round_the_findings_and_the_hash(self):
        """Intent: the ticket's Decided, result rule - the comment holds the verdict, the
        round, the findings and the SHA-256 of the body that was read."""
        self.says(r"comment.{0,80}verdict", r"\bround\b", r"findings", r"sha-256")

    def test_the_session_or_the_batch_computes_the_hash_and_posts_the_comment(self):
        """Intent: the ticket's Decided, result rule - the session or the batch computes
        the hash and posts the comment, because the reviewer can run nothing."""
        self.says(r"(session or the batch|batch or the session).{0,60}(computes?|posts?)",
                  r"reviewer can run nothing|reviewer cannot run (anything|commands)")

    def test_the_hash_is_over_utf8_text_with_lf_endings_and_no_trailing_whitespace(self):
        """Intent: the ticket's Decided, result rule - the hash is taken over the UTF-8
        text with line endings made LF and every whitespace character at the very end
        removed, the last newline included."""
        self.says(r"utf-8", r"\blf\b", r"whitespace.{0,60}(end|trailing)|trailing whitespace",
                  r"last newline|final newline|trailing newline")

    def test_a_review_is_current_when_the_hash_matches_the_body_now(self):
        """Intent: the ticket's Decided, result rule - a review is current when that hash
        matches the body now."""
        self.says(r"current when.{0,60}hash matches|hash matches.{0,60}body")

    def test_a_report_with_no_verdict_or_a_comment_with_no_hash_is_not_a_pass(self):
        """Intent: the ticket's Edge cases, malformed or wrong type - a reviewer's report
        with no verdict, or a review comment with no hash, counts as not reviewed, never
        as a pass."""
        self.says(r"no verdict.{0,120}not reviewed|no hash.{0,120}not reviewed",
                  r"(never|not) (as )?a pass")


class Batch(Skill):
    def test_reviews_run_as_one_daily_batch_and_a_ticket_needed_today_is_reviewed_at_once(self):
        """Intent: the ticket's Decided, batch rule - one daily batch, and a ticket needed
        the same day is reviewed at once."""
        self.says(r"daily batch|batch.{0,40}(each|every|once a) day",
                  r"same day.{0,80}(at once|immediately|now)")

    def test_the_queue_is_every_open_unblocked_gated_ticket_with_no_current_review(self):
        """Intent: the ticket's Decided, batch rule - the queue is every open, unblocked
        ticket whose body passes the spec gate in ticket mode with the class `gated` and
        that has no current review."""
        self.says(r"\bopen\b", r"unblocked", r"ticket mode", r"`?gated`?",
                  r"no current review")

    def test_those_without_the_ready_label_go_first_and_no_label_marks_waiting(self):
        """Intent: the ticket's Decided, batch rule - those without the ready-for-an-agent
        label first; passing the gate is what puts a ticket in the queue, and no label marks
        it as waiting."""
        self.says(r"without the ready.{0,40}label.{0,20}first|first.{0,60}without the ready",
                  r"no label marks")

    def test_a_ticket_with_an_operator_actions_section_is_left_out(self):
        """Intent: the ticket's Decided, batch rule - it leaves out a ticket that has an
        `## Operator actions` section, since that one already reaches a person."""
        self.says(r"operator actions", r"(leaves?|left) out|excluded?|skips?")

    def test_the_batch_labels_a_pass_unlabels_a_fail_and_never_edits_a_body(self):
        """Intent: the ticket's Decided, batch rule - the batch reviews, reports, adds both
        labels to a ticket that passes, takes the ready-for-an-agent label off one that
        fails, and never edits a ticket's body."""
        self.says(r"adds both labels", r"takes the ready.{0,40}label off",
                  r"never edits? (a|the) ticket'?s? body")

    def test_the_oldest_waiting_ticket_goes_first_within_each_group(self):
        """Intent: the ticket's Edge cases, duplicates and ordering - within each group in
        the queue, the oldest waiting ticket goes first, and oldest means the lowest issue
        number."""
        self.says(r"oldest waiting", r"lowest (issue )?number", r"within each group")

    def test_a_ticket_is_reviewed_once_per_text(self):
        """Intent: the ticket's Edge cases, duplicates and ordering - a ticket is reviewed
        once per text."""
        self.says(r"once per text")

    def test_an_empty_queue_is_reported_as_nothing_to_review(self):
        """Intent: the ticket's Edge cases, empty or missing - an empty queue is reported as
        "nothing to review"."""
        self.says(r"(empty queue|queue is empty).{0,80}nothing to review"
                  r"|nothing to review.{0,80}(empty queue|queue is empty)")

    def test_the_state_is_the_comment_so_a_batch_that_stops_halfway_loses_nothing(self):
        """Intent: the ticket's Edge cases, state across runs - the state is the comment on
        the ticket, so a batch that stops halfway loses nothing."""
        self.says(r"state is the comment|comment.{0,40}is the state",
                  r"stops halfway.{0,60}loses nothing|loses nothing")


class BatchLimits(Skill):
    def test_the_time_the_cap_and_the_usage_level_are_the_profiles(self):
        """Intent: the ticket's Decided, batch limits - the time, the daily cap and the usage
        level that ends the day's batch early are the profile's, named in its own rules."""
        self.says(r"\btime\b", r"daily cap|\bcap\b", r"usage level",
                  r"profile'?s?.{0,80}own rules|own rules.{0,40}profile")

    def test_a_profile_without_both_a_time_and_a_cap_has_no_batch(self):
        """Intent: the ticket's Decided, batch limits - a profile that does not name both a
        time and a cap has no batch, and each ticket is reviewed when its session asks."""
        self.says(r"(not|does not) name both a time and a cap.{0,80}no batch"
                  r"|no batch.{0,80}(time and a cap|time and cap)",
                  r"when its session asks")

    def test_with_no_usage_level_the_batch_runs_to_its_cap(self):
        """Intent: the ticket's Decided, batch limits - a profile that names no usage level
        runs the batch to its cap."""
        self.says(r"no usage level.{0,80}(runs?|run) .{0,30}(to|until) (its|the) cap")

    def test_reaching_the_level_or_an_unreadable_reading_ends_the_batch_and_it_says_which(self):
        """Intent: the ticket's Decided, batch limits - reaching the usage level ends the
        day's batch, and so does a usage reading that cannot be made; the batch says
        which."""
        self.says(r"reaching that level ends|reaches? (that|the) level.{0,40}ends?",
                  r"(reading|usage).{0,60}cannot be (made|read)|unreadable",
                  r"says which|say which|reports? which")

    def test_at_the_cap_exactly_no_further_review_starts(self):
        """Intent: the ticket's Edge cases, boundary values - at the cap exactly, no further
        review starts."""
        self.says(r"at the cap.{0,60}no further review")

    def test_an_unreadable_usage_level_or_tracker_ends_the_batch_and_is_never_nothing(self):
        """Intent: the ticket's Edge cases, failed dependency or lookup - an unreadable
        usage level or tracker ends that day's batch before its next review, and is
        reported; it never reads as "nothing to review"."""
        self.says(r"(usage level|tracker).{0,80}(unreadable|cannot be read|fails?)"
                  r"|unreadable.{0,60}(usage|tracker)",
                  r"before (its|the) next review",
                  r"(never|not).{0,40}(reads? as )?[\"']?nothing to review")


if __name__ == "__main__":
    unittest.main()
