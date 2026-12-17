#!/usr/bin/env python3
################################################################################
# File: test_layer_rulings.py
# Path: {PROJECT_ROOT}/tests/test_layer_rulings.py
# Created by: Ryan Severe
# Created: 2026-11-23
# Last Updated: 2026-12-17
# Description: The layer-skill rulings. The workstream-primary and orchestrator
#              skills state that information goes on STATUS and a message is for
#              action, that no rotation starts while Remote Control is on, that
#              a rotation ordered by message ends in a card the operator starts,
#              that the already-fresh orchestrator is judged by a confirmed
#              pickup and not a clock, and that Remote Control is the operator's
#              to switch.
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
PRIMARY = ROOT / "skills" / "workstream-primary" / "procedure.md"
ORCHESTRATOR = ROOT / "skills" / "orchestrator" / "procedure.md"
SPEC = ROOT / "rules" / "spec-response-shape.md"
PRESCRIPTIONS = ROOT / "rules" / "prescriptions.md"
CLAUDE_CODE = ROOT / "rules" / "spec-claude-code.md"


def engineering_bullets() -> list[str]:
    """The bullets of the Engineering section, each with its wrapped continuation
    lines joined. A line starting with whitespace continues the bullet above it."""
    text = PRESCRIPTIONS.read_text(encoding="utf-8")
    match = re.search(r"^## Engineering\s*$", text, re.MULTILINE)
    if match is None:
        raise AssertionError("prescriptions.md: no '## Engineering' heading")
    section = re.split(r"^## ", text[match.end():], maxsplit=1, flags=re.MULTILINE)[0]
    bullets: list[str] = []
    for line in section.splitlines():
        if line.startswith("- "):
            bullets.append(line)
        elif line[:1].isspace() and bullets and bullets[-1] != "":
            bullets[-1] += " " + line.strip()
        elif bullets and bullets[-1] != "":
            # A blank line, rule, or comment marker ends the open bullet.
            bullets.append("")
    return [squash(b) for b in bullets if b.strip()]


def squash(text: str) -> str:
    return " ".join(text.split())


def between(path: Path, start: str, end: str) -> str:
    """The squashed text from `start` up to (not including) `end`, or fail loudly."""
    text = squash(path.read_text(encoding="utf-8"))
    begin = text.find(start)
    if begin < 0:
        raise AssertionError(f"{path.name}: marker not found: {start!r}")
    stop = text.find(end, begin + len(start))
    if stop < 0:
        raise AssertionError(f"{path.name}: end marker not found after {start!r}: {end!r}")
    return text[begin:stop]


def blocks(path: Path) -> list[str]:
    """The squashed bullets and paragraphs of a file. A bullet runs to the next line
    that starts a bullet at the same or a lower indent, or to a blank line; a line
    that is not a bullet continues the block above it."""
    out: list[str] = []
    current: list[str] = []
    indent = 0

    def close() -> None:
        if current:
            out.append(squash(" ".join(current)))
            current.clear()

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            close()
            continue
        lead = len(line) - len(line.lstrip())
        if line.lstrip().startswith("- ") and (not current or lead <= indent):
            close()
            indent = lead
        current.append(line)
    close()
    return out


class LayerRulings(unittest.TestCase):
    def test_primary_status_section_says_status_not_a_message_for_information(self):
        """Intent: ticket 185 Done when - the STATUS section carries the rule that
        information goes on the STATUS line and a message is for action only."""
        section = between(PRIMARY, "## STATUS", "## Title prefix")
        self.assertIn("STATUS, not a message, for information", section)
        self.assertIn("the orchestrator's digest reads it", section)
        self.assertIn("Send a message only when the receiving session has to act on it",
                      section)

    def test_primary_rotation_section_says_no_rotation_while_remote_control_is_on(self):
        """Intent: ticket 185 Done when - workstream-primary's Rotation section says no
        successor starts while Remote Control is on, and the seed is still written."""
        section = between(PRIMARY, "## Rotation", "## Parking")
        self.assertIn("No rotation while Remote Control is on", section)
        self.assertIn("no successor starts until desk mode", section)
        self.assertIn("writes the seed", section)

    def test_handing_off_step_one_proposes_a_card_when_the_app_refuses_the_start(self):
        """Intent: ticket 271 Done when - Handing off step 1 says that when the app refuses
        the start, the session proposes the successor as a card carrying the pickup prompt
        and the same workspace folders, and stays open until the successor has detached."""
        step = between(CLAUDE_CODE, "1. Start the next session", "2. The new session")
        self.assertIn("refuses the start", step)
        self.assertIn("card", step)
        self.assertIn("pickup prompt", step)
        self.assertIn("same workspace folders", step)
        self.assertIn("stays open until the successor has detached", step)

    def test_primary_rotation_section_points_at_the_handing_off_step(self):
        """Intent: ticket 271 Done when - workstream-primary's Rotation section points at
        the Claude Code rule's Handing off step for a refused start."""
        section = between(PRIMARY, "## Rotation", "## Parking")
        self.assertIn("Handing off", section)

    def test_orchestrator_who_rotates_says_no_rotation_while_remote_control_is_on(self):
        """Intent: ticket 185 Done when - the orchestrator's Who rotates says no rotation
        while Remote Control is on, carries a due rotation in the status, and applies
        the same hold to its own rotation."""
        section = between(ORCHESTRATOR, "**Who rotates.**", "**Scope.**")
        self.assertIn("No rotation while Remote Control is on", section)
        self.assertIn("carried in the status", section)
        self.assertIn("ordered when the mode returns to desk", section)
        self.assertIn("holds its own rotation the same way", section)

    def test_morning_step_four_says_message_ordered_rotation_ends_in_a_card(self):
        """Intent: ticket 185 Done when - Morning status step 4 says a rotation ordered by
        message ends in a successor card the operator starts, listed in the status."""
        step = between(ORCHESTRATOR, "4. The successor messages", "**Already fresh.**")
        self.assertIn("told by message to rotate cannot start its successor", step)
        self.assertIn("refuses a session start on a turn that a peer message opened", step)
        self.assertIn("proposes the successor as a card", step)
        self.assertIn("the operator starts it", step)
        self.assertIn("The status lists each waiting card", step)

    def test_primary_title_prefix_section_names_the_own_work_prefixes(self):
        """Intent: the ticket's Done when - the skill's Title prefix section lists
        `pending workers` and `pending ci`, and says a wait on the session's own work
        always names what it waits on."""
        section = between(PRIMARY, "## Title prefix", "## Rotation")
        self.assertIn("`pending workers`", section)
        self.assertIn("`pending ci`", section)
        self.assertIn("always names what it waits on", section)

    def test_primary_title_prefix_section_names_pending_task(self):
        """Intent: the ticket's Done when - the skill's Title prefix section lists
        `pending task` for a wait on a background task the session started."""
        section = between(PRIMARY, "## Title prefix", "## Rotation")
        self.assertIn("`pending task`", section)

    def test_primary_pending_ci_bullet_leaves_background_tasks_to_pending_task(self):
        """Intent: the ticket's Done when - `pending ci` means only the session's own pull
        request's checks, so its bullet no longer mentions a background task."""
        section = between(PRIMARY, "## Title prefix", "## Rotation")
        start = section.index("- `pending ci`:")
        end = section.find(" - `", start + 1)  # the text is squashed to one line
        bullet = section[start:end if end != -1 else None]
        self.assertNotIn("background task", bullet)

    def test_primary_title_prefix_section_counts_eleven_prefixes(self):
        """Intent: the ticket's Done when - with `pending task` added, the section's count
        line reads "The eleven prefixes"."""
        section = between(PRIMARY, "## Title prefix", "## Rotation")
        self.assertIn("The eleven prefixes", section)

    def test_primary_staleness_rule_excludes_pending_task(self):
        """Intent: the ticket's Done when - the staleness rule for `pending <name>` also
        excludes `pending task`, which names no session."""
        rule = between(PRIMARY, "- A `pending <name>` whose session", "- If `list_sessions`")
        self.assertIn("`pending task`", rule)

    def test_orchestrator_title_check_names_pending_task(self):
        """Intent: the ticket's Done when - the orchestrator's title check names
        `pending task`, so it does not report it as a missing session."""
        check = between(ORCHESTRATOR, "- **Title prefixes:**", "- **Rotation calls:**")
        self.assertIn("`pending task`", check)

    def test_primary_title_prefix_section_has_no_unprefixed_case(self):
        """Intent: the ticket's Done when - the skill no longer has a "leaves no prefix"
        case; a wait on the session's own work is never left bare."""
        section = between(PRIMARY, "## Title prefix", "## Rotation")
        self.assertNotIn("leaves no prefix", section)

    def test_primary_staleness_rule_excludes_the_own_work_prefixes(self):
        """Intent: the ticket's Done when - the staleness rule for `pending <name>`
        excludes the literal own-work prefixes, so they are not read as a gone session."""
        rule = between(PRIMARY, "- A `pending <name>` whose session", "- If `list_sessions`")
        self.assertIn("`pending workers`", rule)
        self.assertIn("`pending ci`", rule)

    def test_orchestrator_title_check_does_not_report_own_work_prefixes_as_missing(self):
        """Intent: the ticket's Done when - the orchestrator's title check names
        `pending workers` and `pending ci`, so it does not report them as a missing
        session."""
        check = between(ORCHESTRATOR, "- **Title prefixes:**", "- **Rotation calls:**")
        self.assertIn("`pending workers`", check)
        self.assertIn("`pending ci`", check)

    def test_already_fresh_names_no_time_window(self):
        """Intent: ticket 185's operator ruling - the already-fresh condition replaces the
        one-hour window, so the paragraph names no time window at all."""
        para = between(ORCHESTRATOR, "**Already fresh.**", "**Who rotates.**")
        self.assertIsNone(re.search(r"\blast hour\b|\bwithin the last\b|\bminutes\b", para),
                          para)

    def test_already_fresh_states_the_confirmed_pickup_condition(self):
        """Intent: ticket 185's operator ruling - already fresh means the pickup was confirmed
        from a seed saying the status is pending, with no day-opening message since."""
        para = between(ORCHESTRATOR, "**Already fresh.**", "**Who rotates.**")
        self.assertIn("whose pickup was confirmed from a seed that says the morning "
                      "status is pending", para)
        self.assertIn("no day-opening message handled since", para)
        self.assertIn("skips the self-rotation and runs steps 2 to 4 itself", para)

    def test_set_remote_control_appears_only_in_the_orchestrators_never_sentence(self):
        """Intent: ticket 185 Done when - neither skill's text contains set_remote_control
        except the orchestrator's sentence that it never calls it."""
        self.assertNotIn("set_remote_control", PRIMARY.read_text(encoding="utf-8"))
        text = squash(ORCHESTRATOR.read_text(encoding="utf-8"))
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if "set_remote_control" in s]
        self.assertEqual(len(sentences), 1, sentences)
        self.assertIn("orchestrator never calls `set_remote_control`", sentences[0])

    def test_no_orchestrator_line_tells_it_to_switch_remote_control(self):
        """Intent: ticket 185 Done when - no line tells the orchestrator to turn Remote
        Control on or off; it reads and reports the state only."""
        text = squash(ORCHESTRATOR.read_text(encoding="utf-8"))
        for phrase in ("turn it off", "turns it off", "turn it on", "sets Remote Control"):
            self.assertNotIn(phrase, text)
        section = between(ORCHESTRATOR, "**Remote Control.**", "## Duplicate checks")
        self.assertIn("The operator switches it", section)
        self.assertIn("reports it in the status", section)
        self.assertIn("listed as unknown, never as off", section)

    def test_night_step_reads_and_records_remote_control_state(self):
        """Intent: ticket 185 Done when - the night step reads each session's Remote
        Control state and records it, and points to the operator's to switch."""
        section = between(ORCHESTRATOR, "## Night", "## After a rotation")
        self.assertIn("Read each managed session's Remote Control state and record it",
                      section)
        self.assertIn("Remote Control is the operator's to switch", section)

    def test_primary_modes_say_remote_control_is_the_operators_to_switch(self):
        """Intent: ticket 185 Done when - workstream-primary says Remote Control is the
        operator's to switch, and a primary never sets it."""
        section = squash(PRIMARY.read_text(encoding="utf-8")).split("## Modes", 1)[1]
        self.assertIn("Remote Control is the operator's to switch. Never set it.", section)
        self.assertNotIn("the orchestrator sets Remote Control", section)

    def test_spec_defines_the_status_footer(self):
        """Intent: the ticket's Done when, first item - the response-shape spec has a
        STATUS footer section naming the three fields, saying it is the reply's last
        line, and saying layers 1 and 2 require it."""
        text = SPEC.read_text(encoding="utf-8")
        match = re.search(r"^## STATUS footer\s*$", text, re.MULTILINE)
        if match is None:
            raise AssertionError("no '## STATUS footer' section in the spec")
        section = squash(re.split(r"^## ", text[match.end():], maxsplit=1, flags=re.MULTILINE)[0])
        for field in ("needs operator:", "workers running:", "background tasks:"):
            self.assertIn(field, section)
        self.assertIn("the reply's last line", section)
        self.assertIn("layers 1 and 2", section)

    def test_primary_status_section_says_the_reply_ends_with_the_line(self):
        """Intent: the ticket's Done when, fifth item - the workstream-primary STATUS
        section says the reply ends with the line, and the wrap-up copy matches it
        word for word."""
        section = between(PRIMARY, "## STATUS", "## Title prefix")
        self.assertIn("The reply ends with the STATUS line", section)
        self.assertIn("word for word", section)

    def test_orchestrator_says_layer_1_ends_its_replies_with_the_same_line(self):
        """Intent: the ticket's Done when, fifth item - the orchestrator procedure says
        layer 1 ends its replies with the same STATUS line."""
        text = squash(ORCHESTRATOR.read_text(encoding="utf-8"))
        self.assertIn("layer 1 ends its replies with the same STATUS line", text)

    def test_engineering_section_has_a_line_on_questions_asked_of_a_person(self):
        """Intent: the ticket's Done when, first item - the Engineering section of the
        prescriptions carries a line saying a question asked of a person states what
        happened, then what each answer does. The line sits between the Engineering
        heading and the next heading."""
        matching = [b.lower() for b in engineering_bullets()
                    if "what happened" in b.lower() and "what each answer does" in b.lower()]
        self.assertEqual(len(matching), 1,
                         "expected one Engineering line with 'what happened' and "
                         f"'what each answer does', found {len(matching)}")

    def test_the_question_line_is_a_single_bullet(self):
        """Intent: the ticket's Done when, first item - the rule is one line, in the
        prescriptions' one-line-per-rule form: a wrapped continuation is allowed, a
        second bullet is not, so neither phrase appears in any other Engineering bullet."""
        carrying = [b for b in engineering_bullets()
                    if "what happened" in b.lower() or "what each answer does" in b.lower()]
        self.assertEqual(len(carrying), 1,
                         f"expected the two phrases in one bullet, found {len(carrying)} bullets")
        self.assertIn("what happened", carrying[0].lower())
        self.assertIn("what each answer does", carrying[0].lower())

    def test_repost_rule_takes_its_numbering_from_the_response_shape_spec(self):
        """Intent: ticket 276 Done when - the re-post rule names the response-shape spec
        as the source of its numbering, and no longer says "numbered from DC1" without
        the condition."""
        block = between(PRIMARY, "**Re-post on `needs you`.**", "## Rotation")
        self.assertIn("response-shape", block)
        self.assertNotIn("numbered from DC1, in that one reply", block)

    def test_continuation_line_goes_after_mode_not_on_the_first_line_after_the_header(self):
        """Intent: ticket 276 Done when - the spec's continuation section places the
        continuation line after `Mode:`, in the header the checker reads."""
        section = between(SPEC, "### A reply with no operator message before it",
                          "## STATUS footer")
        self.assertIn("after `Mode:`", section)
        self.assertNotIn("on the first line after the header", section)

    def test_release_pull_request_bullet_requires_a_tightens_a_gate_heading(self):
        """Intent: the ruling that release notes list every change that tightens a gate -
        the bullet in AGENTS.md naming the `dev` to `main` release pull request requires
        a `Tightens a gate` heading in its body, listing each change that refuses
        something accepted before, or reading `None.`"""
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        bullets = [squash(line) for line in text.splitlines()
                   if line.startswith("- ")
                   and "`dev` to `main` release pull request" in line]
        self.assertEqual(len(bullets), 1,
                         f"expected one bullet naming the release pull request, found {len(bullets)}")
        self.assertIn("Tightens a gate", bullets[0])
        self.assertIn("None.", bullets[0])

    def test_holding_pending_desk_bullet_names_night_mode_and_an_away_hold(self):
        """Intent: the ruling that `holding pending desk` also covers an away period in
        which the operator has held every ask - its bullet in the Title prefix section
        names both night mode and an away period."""
        bullets = [b for b in blocks(PRIMARY) if b.startswith("- `holding pending desk`:")]
        self.assertEqual(len(bullets), 1,
                         f"expected one `holding pending desk` bullet, found {len(bullets)}")
        self.assertRegex(bullets[0], r"(?i)\bnight\b")
        self.assertRegex(bullets[0], r"(?i)\baway\b")

    def test_no_line_ties_the_holding_prefix_to_night_mode_alone(self):
        """Intent: the ruling that `holding pending desk` also covers an away hold - no
        bullet or paragraph of the skill that names the prefix ties it to night or
        morning without also naming an away period."""
        offenders = []
        for block in blocks(PRIMARY):
            if "holding pending desk" not in block:
                continue
            rest = block.replace("`holding pending desk`", "").replace("holding pending desk", "")
            if re.search(r"(?i)\b(night|morning)\b", rest) and not re.search(r"(?i)\baway\b", rest):
                offenders.append(block[:100])
        self.assertEqual(offenders, [], "night or morning without away beside the prefix")

    def test_primary_what_it_owns_forbids_its_own_code_edits_on_an_agent_ready_ticket(self):
        """Intent: the ticket's Done when - the What it owns section says that once a
        ticket is agent-ready the primary makes no code or test edits for it, and a
        worker builds it."""
        section = between(PRIMARY, "## What it owns", "## Before a worker starts")
        self.assertIn("agent-ready", section)
        self.assertIn("no code or test edits", section)

    def test_primary_what_it_owns_names_the_live_tuning_exception(self):
        """Intent: the ticket's Done when - the What it owns section names the one
        exception to the no-edits rule: a tuning loop the operator is driving live."""
        section = between(PRIMARY, "## What it owns", "## Before a worker starts")
        self.assertIn("the one exception is a tuning loop the operator is driving live",
                      section.lower())

    def test_primary_no_code_edits_rule_sits_in_what_it_owns(self):
        """Intent: the ticket's Done when - the no-edits rule is stated once, inside
        What it owns, and nowhere else in the skill."""
        phrase = "no code or test edits"
        section = between(PRIMARY, "## What it owns", "## Before a worker starts")
        self.assertIn(phrase, section)
        whole = squash(PRIMARY.read_text(encoding="utf-8"))
        self.assertEqual(whole.count(phrase), 1)


if __name__ == "__main__":
    unittest.main()
