#!/usr/bin/env python3
################################################################################
# File: test_claude_render.py
# Path: {PROJECT_ROOT}/tests/test_claude_render.py
# Created by: Ryan Severe
# Created: 2026-11-13
# Last Updated: 2026-12-21
# Description: Tests for Claude Code as a render target - rules, skills and agents -
#              and for the tool table Copilot, Cursor and Claude Code share. Covers
#              rule scope rendering, the skill root, agent frontmatter, a fake
#              fourth tool, drift on a rendered file, the local settings ignore and
#              the profile's title_prefixes override of the title-prefix vocabulary.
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

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sync  # noqa: E402

SHA = "abc1234"
# The example with every shipped gate consented, because a render refuses without a lock.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from locked_example import locked_example  # noqa: E402

EXAMPLE = locked_example()
MANIFEST = sync.load_profile(EXAMPLE)
DEFAULTS = MANIFEST.get("defaults") or {}
EXERCISES = ["rules/**", "agents/**", "skills/**", "examples/profile/**"]


def plan_for(profile_dir: Path = EXAMPLE, manifest: dict = MANIFEST) -> sync.Plan:
    return sync.build_plan("t", {"estate": True}, DEFAULTS, SHA, manifest,
                           profile_dir=profile_dir)


def plan_for_defaults(defaults: dict) -> sync.Plan:
    return sync.build_plan("t", {"estate": True}, defaults, SHA, MANIFEST, profile_dir=EXAMPLE)


def frontmatter(text: str) -> str:
    return text.split("---\n", 2)[1] if text.startswith("---\n") else ""


class ClaudeRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan_for()

    def test_always_on_rule_has_no_paths_and_no_frontmatter(self):
        text = self.plan[".claude/rules/estate.md"]
        self.assertTrue(text.startswith("<!-- generated from "), text[:60])
        self.assertNotIn("paths:", text)

    def test_scoped_rule_has_a_paths_list(self):
        text = self.plan[".claude/rules/python.md"]
        self.assertTrue(text.startswith('---\npaths:\n  - "**/*.py"\n---\n'), text[:80])

    def test_on_demand_rule_is_not_rendered(self):
        self.assertIn(".github/rules/personal.md", self.plan)
        self.assertNotIn(".claude/rules/personal.md", self.plan)

    def test_conventions_are_not_rendered(self):
        conventions = {"description": "d"}
        self.assertIsNone(sync.render_claude_rule(conventions, "b", SHA))

    def test_no_claude_md(self):
        self.assertNotIn("CLAUDE.md", self.plan)
        self.assertFalse([p for p in self.plan if p.endswith("CLAUDE.md")])

    def test_copilot_and_cursor_rules_are_unchanged(self):
        meta = {"description": "d", "scope": "**/*.py"}
        self.assertEqual(sync.TOOLS[0].rule(meta, "b", SHA), sync.render_copilot(meta, "b", SHA))
        self.assertEqual(sync.TOOLS[1].rule(meta, "b", SHA), sync.render_cursor(meta, "b", SHA))
        self.assertIsNone(sync.TOOLS[0].rule({"description": "d"}, "b", SHA))


class RuleTools(unittest.TestCase):
    """A rule's optional tools: key limits which rows of TOOLS render it."""

    def setUp(self):
        sync.set_stamp_source(MANIFEST)

    def rendered(self, **meta) -> sync.Plan:
        plan = sync.Plan()
        sync.add_rules(plan, "x", {"description": "d", "alwaysApply": True, **meta}, "b", SHA)
        return plan

    def test_a_claude_only_rule_renders_to_claude_alone(self):
        self.assertEqual(list(self.rendered(tools=["claude"])), [".claude/rules/x.md"])

    def test_a_rule_without_tools_renders_to_every_tool(self):
        self.assertEqual(
            set(self.rendered()),
            {t.rule_path.format(id="x") for t in sync.TOOLS})

    def test_an_unknown_tool_name_is_refused(self):
        with self.assertRaises(sync.SyncError) as caught:
            self.rendered(tools=["claude", "emacs"])
        self.assertIn("emacs", str(caught.exception))

    def test_tools_on_an_on_demand_rule_is_refused(self):
        with self.assertRaises(sync.SyncError):
            self.rendered(tools=["claude"], alwaysApply=False)

    def test_the_claude_code_rule_renders_for_claude_only(self):
        defaults = {**DEFAULTS, "tier2": list(DEFAULTS.get("tier2", [])) + ["claude-code"]}
        plan = plan_for_defaults(defaults)
        self.assertIn(".claude/rules/claude-code.md", plan)
        self.assertNotIn(".cursor/rules/claude-code.mdc", plan)
        self.assertNotIn(".github/instructions/claude-code.instructions.md", plan)
        self.assertFalse([p for p in plan if "claude-code" in p and not p.startswith(".claude/")])

    def test_the_claude_code_rule_carries_the_handing_off_section_for_claude_only(self):
        """Intent: Claude Code's rendered rule tells the session how to start the next
        session after a handoff, and no other tool's render carries that section."""
        defaults = {**DEFAULTS, "tier2": list(DEFAULTS.get("tier2", [])) + ["claude-code"]}
        plan = plan_for_defaults(defaults)
        self.assertIn("## Handing off", plan[".claude/rules/claude-code.md"].splitlines())
        carriers = [path for path, text in plan.items()
                    if "## Handing off" in text.splitlines()]
        self.assertEqual(carriers, [".claude/rules/claude-code.md"])

    def test_the_claude_code_rule_carries_the_tangents_section_for_claude_only(self):
        """Intent: Claude Code's rendered rule tells the session to send a tangent to a
        linked side session, and no other tool's render carries that section."""
        defaults = {**DEFAULTS, "tier2": list(DEFAULTS.get("tier2", [])) + ["claude-code"]}
        plan = plan_for_defaults(defaults)
        self.assertIn("## Tangents", plan[".claude/rules/claude-code.md"].splitlines())
        carriers = [path for path, text in plan.items()
                    if "## Tangents" in text.splitlines()]
        self.assertEqual(carriers, [".claude/rules/claude-code.md"])

    def test_the_claude_code_rule_carries_the_other_sessions_section_for_claude_only(self):
        """Intent: Claude Code's rendered rule tells the session to message other
        sessions directly, and no other tool's render carries that section."""
        defaults = {**DEFAULTS, "tier2": list(DEFAULTS.get("tier2", [])) + ["claude-code"]}
        plan = plan_for_defaults(defaults)
        self.assertIn("## Other sessions", plan[".claude/rules/claude-code.md"].splitlines())
        carriers = [path for path, text in plan.items()
                    if "## Other sessions" in text.splitlines()]
        self.assertEqual(carriers, [".claude/rules/claude-code.md"])

    def test_the_claude_code_rule_carries_the_detach_step_for_claude_only(self):
        """Intent: Claude Code's rendered rule tells the new session to detach itself
        before it picks up, and no other rendered file carries that step."""
        defaults = {**DEFAULTS, "tier2": list(DEFAULTS.get("tier2", [])) + ["claude-code"]}
        plan = plan_for_defaults(defaults)
        step = "detaches itself first"
        self.assertIn(step, plan[".claude/rules/claude-code.md"])
        carriers = [path for path, text in plan.items() if step in text]
        self.assertEqual(carriers, [".claude/rules/claude-code.md"])

    def test_the_claude_code_rule_quotes_the_reply_marker_exactly(self):
        sys.path.insert(0, str(sync.ROOT / "responses"))
        import claude
        text = (sync.RULES_DIR / "spec-claude-code.md").read_text(encoding="utf-8")
        self.assertIn(claude.REPLY_MARKER, text)
        # Every mention of the marker is the whole constant, never a paraphrase of it.
        self.assertEqual(text.count(claude.REPLY_MARKER), text.upper().count("REPLY STARTS HERE"))


class ClaudeSkills(unittest.TestCase):
    def test_skill_renders_with_assets_identically_to_the_other_roots(self):
        plan = plan_for()
        claude = {k.split("/", 2)[2]: v for k, v in plan.items()
                  if k.startswith(".claude/skills/")}
        github = {k.split("/", 2)[2]: v for k, v in plan.items()
                  if k.startswith(".github/skills/")}
        self.assertTrue(claude)
        self.assertEqual(claude, github)
        self.assertTrue(any(name.endswith("/SKILL.md") for name in claude))
        self.assertTrue(any(not name.endswith("/SKILL.md") for name in claude), "no asset")


class ClaudeAgents(unittest.TestCase):
    def setUp(self):
        sync.set_stamp_source(MANIFEST)
        self.warnings: list[str] = []

    def render(self, **meta) -> str:
        return sync.render_claude_agent({"name": "x", "description": "d", **meta}, "body", SHA,
                                        self.warnings.append)

    def test_tools_map_deduplicated_in_first_seen_order(self):
        head = frontmatter(self.render(tools=["read", "search", "edit", "execute",
                                              "execute/runInTerminal", "agent"]))
        self.assertIn("tools: Read, Grep, Glob, Edit, Write, Bash, PowerShell, Agent\n", head)
        self.assertEqual(self.warnings, [])

    def test_subsumed_terminal_tools_are_silent(self):
        head = frontmatter(self.render(tools=["read", "execute/getTerminalOutput",
                                              "execute/killTerminal", "execute/testFailure"]))
        self.assertIn("tools: Read\n", head)
        self.assertEqual(self.warnings, [])

    def test_unmapped_tool_is_dropped_with_a_warning_naming_agent_and_tool(self):
        head = frontmatter(self.render(tools=["read", "web"]))
        self.assertIn("tools: Read\n", head)
        self.assertEqual(len(self.warnings), 1)
        self.assertIn("x", self.warnings[0])
        self.assertIn("'web'", self.warnings[0])

    def test_skill_maps_to_the_claude_code_skill_tool(self):
        head = frontmatter(self.render(tools=["read", "skill"]))
        self.assertIn("tools: Read, Skill\n", head)
        self.assertEqual(self.warnings, [])

    def test_skill_listed_twice_renders_once(self):
        head = frontmatter(self.render(tools=["skill", "read", "skill"]))
        self.assertIn("tools: Skill, Read\n", head)
        self.assertEqual(self.warnings, [])

    def test_capitalised_or_plural_skill_is_dropped_with_a_warning_never_granted(self):
        head = frontmatter(self.render(tools=["read", "Skill", "skills"]))
        self.assertIn("tools: Read\n", head)
        self.assertEqual(len(self.warnings), 2)
        for warning, name in zip(self.warnings, ("'Skill'", "'skills'")):
            self.assertIn("no Claude Code equivalent", warning)
            self.assertIn(name, warning)

    def test_the_four_working_roles_get_skill_and_the_two_reviewers_do_not(self):
        def allowlist(name: str) -> list[str]:
            meta, body = sync.load_doc(sync.AGENTS_DIR / name / "definition.md", "name")
            head = frontmatter(sync.render_claude_agent(meta, body, SHA, self.warnings.append))
            line = [x for x in head.splitlines() if x.startswith("tools:")][0]
            return line.removeprefix("tools:").strip().split(", ")

        for name in ("coder", "test-writer", "qa", "design-partner"):
            with self.subTest(agent=name):
                self.assertIn("Skill", allowlist(name))
        for name in ("auditor", "fact-keeper"):
            with self.subTest(agent=name):
                self.assertNotIn("Skill", allowlist(name))

    def test_omitted_tools_stay_omitted(self):
        self.assertNotIn("tools:", frontmatter(self.render()))

    def test_agents_key_is_not_rendered_and_does_not_warn(self):
        head = frontmatter(self.render(tools=["read"], agents=["Explore"]))
        self.assertNotIn("agents:", head)
        self.assertEqual(self.warnings, [])

    def test_model_defaults_to_inherit_and_is_rendered_when_set(self):
        self.assertIn("model: inherit\n", frontmatter(self.render()))
        self.assertIn("model: sonnet\n", frontmatter(self.render(model="sonnet")))

    def test_field_order(self):
        head = frontmatter(self.render(tools=["read"]))
        keys = [line.split(":")[0] for line in head.splitlines() if not line.startswith(" ")]
        self.assertEqual(keys, ["name", "description", "tools", "model"])

    def test_an_all_unmapped_tool_list_refuses(self):
        with self.assertRaises(sync.SyncError):
            self.render(tools=["web"])

    def test_copilot_agent_ignores_model(self):
        meta = {"name": "x", "description": "d", "tools": ["read"], "model": "sonnet"}
        copilot = sync.TOOLS[0].agent(meta, "b", SHA, self.warnings.append)
        self.assertEqual(copilot, sync.render_agent(meta, "b", SHA))
        self.assertNotIn("model", copilot)

    def test_plan_has_claude_agents_for_interactive_roles_without_an_agents_warning(self):
        plan = plan_for()
        self.assertIn(".claude/agents/coder.md", plan)
        self.assertIn("model: sonnet\n", frontmatter(plan[".claude/agents/coder.md"]))
        self.assertIn("model: inherit\n", frontmatter(plan[".claude/agents/auditor.md"]))
        self.assertFalse([w for w in plan.warnings if "agents:" in w], plan.warnings)
        self.assertFalse([p for p in plan if p.startswith(".cursor/agents")])

    def test_core_models_follow_the_split(self):
        for name, model in (("coder", "sonnet"), ("test-writer", "sonnet"),
                            ("fact-keeper", "sonnet"), ("auditor", "inherit"),
                            ("qa", "inherit"), ("design-partner", "inherit")):
            with self.subTest(agent=name):
                meta, _ = sync.load_doc(sync.AGENTS_DIR / name / "definition.md", "name")
                self.assertEqual(meta["model"], model)

    def test_an_invalid_model_is_refused(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name) / "profile"
        shutil.copytree(EXAMPLE, folder)
        agent = folder / "seeds" / "agents" / "odd" / "definition.md"
        agent.parent.mkdir(parents=True)
        agent.write_text("---\nname: odd\ndescription: d\nmodel: gpt\n---\nbody\n",
                         encoding="utf-8", newline="\n")
        with self.assertRaises(sync.SyncError) as caught:
            plan_for(folder)
        self.assertIn("model", str(caught.exception))


class ToolTable(unittest.TestCase):
    def test_a_fourth_tool_is_a_table_row_only(self):
        fake = sync.Tool(
            "fake", ".fake/rules/{id}.txt",
            lambda meta, body, sha: f"rule:{meta['id'] if 'id' in meta else 'x'}",
            ".fake/skills", ".fake/agents/{name}.txt",
            lambda meta, body, sha, warn: f"agent:{meta['name']}",
            lambda repo: 0)
        with mock.patch.object(sync, "TOOLS", sync.TOOLS + (fake,)):
            plan = plan_for()
        self.assertIn(".fake/rules/estate.txt", plan)
        self.assertIn(".fake/rules/python.txt", plan)
        self.assertTrue([p for p in plan if p.startswith(".fake/skills/") and
                         p.endswith("/SKILL.md")])
        self.assertEqual(plan[".fake/agents/coder.txt"], "agent:coder")

    def test_every_row_names_distinct_output(self):
        paths = [t.rule_path for t in sync.TOOLS]
        self.assertEqual(len(set(paths)), len(paths))

    def test_owned_paths_cover_the_claude_directories(self):
        for sub in ("rules", "skills", "agents"):
            self.assertIn(f".claude/{sub}/", sync.SELF_RENDERED)
            self.assertIn(f".claude/{sub}", sync.RENDER_DIRS)
        self.assertNotIn(".claude/", sync.SELF_RENDERED)


def init_repo(test: unittest.TestCase) -> Path:
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    repo = Path(tmp.name)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(["git", "init", "--quiet", str(repo)], check=True, env=env,
                   capture_output=True, timeout=60)
    return repo


class ClaudeOwnership(unittest.TestCase):
    IDENT = {"name": "n", "email": "n@example.invalid"}

    def test_check_reports_drift_on_a_hand_edited_rule(self):
        repo = init_repo(self)
        plan = plan_for()
        with mock.patch("builtins.print"):
            sync.emit(repo, plan, True, ident=self.IDENT)
            self.assertEqual(sync.emit(repo, plan, False, ident=self.IDENT), 0)
            rule = repo / ".claude" / "rules" / "estate.md"
            rule.write_text(rule.read_text(encoding="utf-8") + "edited\n", encoding="utf-8")
            self.assertGreaterEqual(sync.emit(repo, plan, False, ident=self.IDENT), 1)

    def test_orphaned_claude_files_are_found(self):
        repo = init_repo(self)
        plan = plan_for()
        with mock.patch("builtins.print"):
            sync.emit(repo, plan, True, ident=self.IDENT)
        smaller = {k: v for k, v in plan.items() if k != ".claude/rules/python.md"
                   and k != ".claude/agents/coder.md"}
        self.assertEqual(sync.find_orphans(repo, smaller),
                         [".claude/agents/coder.md", ".claude/rules/python.md"])

    def test_local_settings_is_ignored_and_never_touched(self):
        repo = init_repo(self)
        local = repo / ".claude" / "settings.local.json"
        local.parent.mkdir(parents=True)
        local.write_text('{"permissions": {}}\n', encoding="utf-8")
        plan = plan_for()
        with mock.patch("builtins.print"):
            self.assertEqual(sync.ensure_claude_local_ignored(repo, write=False), 1)
            self.assertEqual(sync.ensure_claude_local_ignored(repo, write=True), 1)
            self.assertEqual(sync.ensure_claude_local_ignored(repo, write=True), 0)
            sync.emit(repo, plan, True, ident=self.IDENT)
        self.assertNotIn(".claude/settings.local.json", plan)
        self.assertEqual(sync.find_orphans(repo, plan), [])
        self.assertEqual(sync.find_foreign(repo, plan), [])
        self.assertEqual(local.read_text(encoding="utf-8"), '{"permissions": {}}\n')
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        found = subprocess.run(["git", "check-ignore", "-q", ".claude/settings.local.json"],
                               cwd=repo, env=env, timeout=60)
        self.assertEqual(found.returncode, 0)


class ClaudeWorktreesIgnored(unittest.TestCase):
    """Claude Code's isolated worktrees live under .claude/worktrees/; unignored, they dirty
    the checkout and block rollouts."""

    def ignored(self, repo: Path) -> bool:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return subprocess.run(["git", "check-ignore", "-q", ".claude/worktrees/x/a.py"],
                              cwd=repo, env=env, timeout=60).returncode == 0

    def test_write_adds_the_ignore_and_keeps_existing_lines(self):
        repo = init_repo(self)
        (repo / ".gitignore").write_text("node_modules/", encoding="utf-8")
        with mock.patch("builtins.print"):
            self.assertEqual(sync.ensure_claude_worktrees_ignored(repo, write=True), 1)
        self.assertTrue(self.ignored(repo))
        text = (repo / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("node_modules/\n"))
        self.assertIn("# Claude Code's isolated worktrees; unignored, they dirty the checkout "
                      "and block rollouts\n.claude/worktrees/\n", text)

    def test_check_reports_without_writing(self):
        repo = init_repo(self)
        with mock.patch("builtins.print"):
            self.assertEqual(sync.ensure_claude_worktrees_ignored(repo, write=False), 1)
        self.assertFalse((repo / ".gitignore").exists())

    def test_a_repo_that_already_ignores_it_is_left_alone(self):
        repo = init_repo(self)
        (repo / ".gitignore").write_text(".claude/worktrees/\n", encoding="utf-8")
        before = (repo / ".gitignore").read_text(encoding="utf-8")
        self.assertEqual(sync.ensure_claude_worktrees_ignored(repo, write=True), 0)
        self.assertEqual((repo / ".gitignore").read_text(encoding="utf-8"), before)

    def test_both_rollout_paths_call_it(self):
        source = Path(sync.__file__).read_text(encoding="utf-8")
        self.assertEqual(source.count("ensure_claude_worktrees_ignored(repo,"), 2)


class ToolSelection(unittest.TestCase):
    """A profile's top-level tools: list chooses which rows of TOOLS sync renders."""

    IDENT = {"name": "n", "email": "n@example.invalid"}
    CURSOR_ONLY = (".cursor/",)
    COPILOT_ONLY = (".github/instructions/", ".github/skills/", ".github/agents/",
                    ".github/prompts/")

    def manifest(self, **extra) -> dict:
        return {**MANIFEST, **extra}

    def plan(self, **extra) -> sync.Plan:
        return plan_for(manifest=self.manifest(**extra))

    def test_absent_renders_every_row_exactly_as_before(self):
        absent = {k: v for k, v in MANIFEST.items() if k != "tools"}
        every = self.plan(tools=[t.name for t in sync.TOOLS])
        self.assertEqual(dict(plan_for(manifest=absent)), dict(every))
        self.assertTrue([p for p in every if p.startswith(".cursor/")])
        self.assertTrue([p for p in every if p.startswith(".github/prompts/")])

    def test_claude_only_drops_the_other_tools_paths(self):
        plan = self.plan(tools=["claude"])
        for prefix in self.CURSOR_ONLY + self.COPILOT_ONLY:
            self.assertEqual([p for p in plan if p.startswith(prefix)], [], prefix)
        self.assertIn(".claude/rules/estate.md", plan)
        self.assertTrue([p for p in plan if p.startswith(".claude/skills/")])
        self.assertTrue([p for p in plan if p.startswith(".claude/agents/")])

    def test_shared_output_survives_a_narrow_selection(self):
        plan = self.plan(tools=["claude"])
        self.assertIn("AGENTS.md", plan)
        self.assertIn(".github/rules/personal.md", plan)
        self.assertTrue([p for p in plan if p.startswith(".github/scripts/")])

    def test_copilot_alone_keeps_prompts_and_drops_claude_and_cursor(self):
        plan = self.plan(tools=["copilot"])
        self.assertTrue([p for p in plan if p.startswith(".github/prompts/")])
        self.assertEqual([p for p in plan if p.startswith((".cursor/", ".claude/"))], [])

    def test_unknown_name_is_refused_naming_the_known_rows(self):
        with self.assertRaises(sync.SyncError) as caught:
            self.plan(tools=["claude", "emacs"])
        self.assertIn("emacs", str(caught.exception))
        self.assertIn("copilot", str(caught.exception))

    def test_empty_list_is_refused(self):
        with self.assertRaises(sync.SyncError):
            self.plan(tools=[])

    def test_duplicate_is_refused(self):
        with self.assertRaises(sync.SyncError) as caught:
            self.plan(tools=["claude", "claude"])
        self.assertIn("claude", str(caught.exception))

    def test_a_non_list_is_refused(self):
        with self.assertRaises(sync.SyncError):
            self.plan(tools="claude")

    def test_the_loader_refuses_a_bad_list_naming_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "profile.yaml").write_text("source: {}\ntools: [claude, claude]\n",
                                                    encoding="utf-8")
            with self.assertRaises(sync.SyncError) as caught:
                sync.load_profile(Path(tmp))
        self.assertIn("profile.yaml", str(caught.exception))

    def test_a_rule_for_a_deselected_tool_renders_nowhere_and_does_not_raise(self):
        sync.set_stamp_source(MANIFEST)
        plan = sync.Plan()
        chosen = tuple(t for t in sync.TOOLS if t.name == "claude")
        sync.add_rules(plan, "x", {"description": "d", "alwaysApply": True,
                                   "tools": ["cursor"]}, "b", SHA, tools=chosen)
        self.assertEqual(list(plan), [])

    def test_a_rules_own_tools_intersect_with_the_profiles(self):
        sync.set_stamp_source(MANIFEST)
        plan = sync.Plan()
        chosen = tuple(t for t in sync.TOOLS if t.name in ("claude", "cursor"))
        sync.add_rules(plan, "x", {"description": "d", "alwaysApply": True,
                                   "tools": ["copilot", "claude"]}, "b", SHA, tools=chosen)
        self.assertEqual(list(plan), [".claude/rules/x.md"])

    def test_cursor_hooks_do_not_render_when_cursor_is_deselected(self):
        cfg = {"estate": True, "hooks": True}
        on = sync.build_plan("t", cfg, DEFAULTS, SHA, self.manifest(tools=["cursor", "claude"]),
                             profile_dir=EXAMPLE)
        off = sync.build_plan("t", cfg, DEFAULTS, SHA, self.manifest(tools=["claude"]),
                              profile_dir=EXAMPLE)
        self.assertTrue([p for p in on if p.startswith(".cursor/hooks")])
        self.assertEqual([p for p in off if p.startswith(".cursor/")], [])

    def test_a_deselected_tools_stamped_files_are_removed_on_the_next_write(self):
        repo = init_repo(self)
        with mock.patch("builtins.print"):
            sync.emit(repo, plan_for(), True, ident=self.IDENT)
        old = repo / ".cursor" / "rules" / "x.mdc"
        old.parent.mkdir(parents=True, exist_ok=True)
        old.write_text(f"<!-- {sync.STAMP_MARKER}abc -->\nbody\n", encoding="utf-8")
        narrow = self.plan(tools=["claude"])
        orphans = sync.find_orphans(repo, narrow)
        self.assertIn(".cursor/rules/x.mdc", orphans)
        self.assertIn(".cursor/rules/estate.mdc", orphans)
        self.assertIn(".github/instructions/estate.instructions.md", orphans)
        self.assertIn(".github/prompts/sitrep.prompt.md", orphans)
        self.assertEqual([o for o in orphans if o.startswith(".claude/")], [])

    def test_the_example_profile_documents_the_key(self):
        text = (EXAMPLE / "profile.yaml").read_text(encoding="utf-8")
        self.assertIn("\n# tools: [claude]", text)


class TitlePrefixes(unittest.TestCase):
    """A profile's title_prefixes list replaces the title-prefix hook's default vocabulary
    whole, is rendered as the target's prefixes.yaml beside hook.py, and is validated first."""

    RENDERED = ".claude/hooks/title-prefix/prefixes.yaml"
    DEFAULT = sync.ROOT / "hooks" / "title-prefix" / "prefixes.yaml"
    OWN = [{"prefix": "blocked", "rule": "ask"},
           {"label": "waiting <x>", "pattern": "waiting .+", "rule": "no-ask"},
           {"prefix": "idle", "rule": "unchecked"}]

    def plan(self, **extra) -> sync.Plan:
        return sync.build_plan("t", {"estate": True, "hooks": True}, DEFAULTS, SHA,
                               {**MANIFEST, **extra}, profile_dir=EXAMPLE)

    def entries(self, plan: sync.Plan) -> list[dict]:
        return yaml.safe_load(plan[self.RENDERED])["prefixes"]

    def test_no_key_renders_the_cores_default_of_eleven(self):
        entries = self.entries(self.plan())
        self.assertEqual(len(entries), 11)
        shipped = yaml.safe_load(self.DEFAULT.read_text(encoding="utf-8"))["prefixes"]
        self.assertEqual(entries, shipped)

    def test_a_key_renders_exactly_its_entries(self):
        self.assertEqual(self.entries(self.plan(title_prefixes=self.OWN)), self.OWN)

    def test_the_rendered_vocabulary_is_one_the_hook_loads(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "title_prefix_hook", sync.ROOT / "hooks" / "title-prefix" / "hook.py")
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefixes.yaml"
            path.write_text(self.plan(title_prefixes=self.OWN)[self.RENDERED], encoding="utf-8")
            self.assertEqual(hook.load_entries(path), self.OWN)

    def test_the_key_changes_nothing_else_rendered(self):
        plain, own = self.plan(), self.plan(title_prefixes=self.OWN)
        self.assertEqual({k: v for k, v in plain.items() if k != self.RENDERED},
                         {k: v for k, v in own.items() if k != self.RENDERED})

    def test_a_malformed_key_refuses_the_render_naming_the_entry(self):
        bad = {
            "not a list": ("prefixes", "title_prefixes"),
            "empty list": ([], "title_prefixes"),
            "entry not a mapping": (["needs you"], "title_prefixes[0]"),
            "no rule": ([{"prefix": "a", "rule": "ask"}, {"prefix": "b"}], "title_prefixes[1]"),
            "unknown rule": ([{"prefix": "a", "rule": "block"}], "title_prefixes[0]"),
            "prefix and pattern": ([{"prefix": "a", "pattern": "a", "label": "a", "rule": "ask"}],
                                   "title_prefixes[0]"),
            "pattern without label": ([{"pattern": "a.+", "rule": "ask"}], "title_prefixes[0]"),
            "label without pattern": ([{"label": "a", "rule": "ask"}], "title_prefixes[0]"),
            "unknown key": ([{"prefix": "a", "rule": "ask", "note": "x"}], "title_prefixes[0]"),
            "empty prefix": ([{"prefix": " ", "rule": "ask"}], "title_prefixes[0]"),
            "bad pattern": ([{"label": "a", "pattern": "(", "rule": "ask"}], "title_prefixes[0]"),
        }
        for name, (value, where) in bad.items():
            with self.subTest(case=name):
                with self.assertRaises(sync.SyncError) as caught:
                    self.plan(title_prefixes=value)
                self.assertIn(where, str(caught.exception))

    def test_the_loader_refuses_a_malformed_key_naming_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "profile.yaml").write_text(
                "source: {}\ntitle_prefixes:\n  - prefix: a\n    rule: nope\n", encoding="utf-8")
            with self.assertRaises(sync.SyncError) as caught:
                sync.load_profile(Path(tmp))
        self.assertIn("profile.yaml", str(caught.exception))
        self.assertIn("title_prefixes[0]", str(caught.exception))

    def test_a_target_without_hooks_renders_no_vocabulary(self):
        plan = sync.build_plan("t", {"estate": True}, DEFAULTS, SHA,
                               {**MANIFEST, "title_prefixes": self.OWN}, profile_dir=EXAMPLE)
        self.assertNotIn(self.RENDERED, plan)

    def test_the_example_profile_documents_the_key(self):
        text = (EXAMPLE / "profile.yaml").read_text(encoding="utf-8")
        self.assertIn("\n# title_prefixes:", text)

    def test_the_example_profile_documents_the_activity_mark(self):
        text = (EXAMPLE / "profile.yaml").read_text(encoding="utf-8")
        self.assertIn("activity:", text.split("# title_prefixes:", 1)[1].split("\ndefaults:")[0])

    WITH_ACTIVITY = [{"prefix": "blocked", "rule": "ask", "activity": "waiting"},
                     {"label": "gone <x>", "pattern": "gone .+", "rule": "unchecked",
                      "activity": "over"},
                     {"prefix": "idle", "rule": "unchecked"}]

    def test_an_activity_mark_renders_with_its_entry(self):
        self.assertEqual(self.entries(self.plan(title_prefixes=self.WITH_ACTIVITY)),
                         self.WITH_ACTIVITY)

    def test_the_rendered_vocabulary_with_marks_is_one_the_hook_loads(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "title_prefix_hook", sync.ROOT / "hooks" / "title-prefix" / "hook.py")
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefixes.yaml"
            path.write_text(self.plan(title_prefixes=self.WITH_ACTIVITY)[self.RENDERED],
                            encoding="utf-8")
            self.assertEqual(hook.load_entries(path), self.WITH_ACTIVITY)

    def test_the_cores_default_renders_its_marks(self):
        marks = {e.get("prefix") or e["label"]: e["activity"]
                 for e in self.entries(self.plan()) if "activity" in e}
        self.assertEqual(marks, {"pending push": "waiting", "pending workers": "waiting",
                                 "pending ci": "waiting", "pending task": "waiting",
                                 "complete": "over", "parked until <x>": "over"})

    def test_a_bad_activity_mark_refuses_the_render_naming_the_entry(self):
        for label, mark in (("unknown", "later"), ("empty", ""), ("a number", 3),
                            ("a list", ["over"]), ("idle is the absence", "idle")):
            with self.subTest(case=label):
                with self.assertRaises(sync.SyncError) as caught:
                    self.plan(title_prefixes=[{"prefix": "a", "rule": "ask"},
                                              {"prefix": "b", "rule": "ask", "activity": mark}])
                self.assertIn("title_prefixes[1]", str(caught.exception))
                self.assertIn("activity", str(caught.exception))

    def test_the_other_unknown_keys_are_still_refused(self):
        with self.assertRaises(sync.SyncError):
            self.plan(title_prefixes=[{"prefix": "a", "rule": "ask", "note": "x"}])
        with self.assertRaises(sync.SyncError):
            self.plan(title_prefixes=[{"pattern": "a.+", "rule": "ask", "activity": "over"}])


class ActivityEvents(unittest.TestCase):
    """The four events and the list form render for Claude Code and are refused for a tool that
    has no such event."""

    def hooks(self, plan: sync.Plan) -> dict:
        return json.loads(plan[".claude/settings.json"])["hooks"]

    def test_the_shipped_activity_hook_registers_under_five_claude_code_events(self):
        plan = sync.build_plan("t", {"hooks": True}, DEFAULTS, SHA,
                               {**MANIFEST, "tools": ["claude"]}, profile_dir=EXAMPLE)
        hooks = self.hooks(plan)
        for native in ("UserPromptSubmit", "Stop", "Interrupt", "StopFailure", "SessionEnd"):
            with self.subTest(native=native):
                commands = [h["command"] for group in hooks[native] for h in group["hooks"]]
                self.assertTrue([c for c in commands if "/activity/hook.py" in c], commands)

    def test_the_activity_hook_is_not_rendered_for_the_other_tools(self):
        plan = sync.build_plan("t", {"hooks": True}, DEFAULTS, SHA,
                               {**MANIFEST, "tools": ["claude", "cursor", "copilot"]},
                               profile_dir=EXAMPLE)
        self.assertFalse([k for k in plan if k.startswith(".cursor/") and "activity" in k])
        self.assertNotIn("activity", plan.get(".cursor/hooks.json", ""))

    def test_a_hook_on_a_new_event_is_refused_for_a_tool_that_has_none(self):
        for event in ("turn.start", "turn.interrupted", "turn.failed", "session.end"):
            for tool in ("cursor", "copilot"):
                with self.subTest(event=event, tool=tool):
                    spec = {"event": event, "kind": "observer", "run": ["x"], "tools": [tool]}
                    with self.assertRaises(sync.SyncError) as caught:
                        sync.hook_spec(spec, "hooks/x/hook.yaml")
                    self.assertIn(event, str(caught.exception))

    def test_the_list_form_is_checked_per_event_per_tool(self):
        spec = {"event": ["turn.end", "turn.start"], "kind": "observer", "run": ["x"],
                "tools": ["claude", "cursor"]}
        with self.assertRaises(sync.SyncError) as caught:
            sync.hook_spec(spec, "hooks/x/hook.yaml")
        self.assertIn("turn.start", str(caught.exception))
        self.assertEqual(sync.hook_spec({**spec, "tools": ["claude"]}, "w")["tools"], ["claude"])


if __name__ == "__main__":
    unittest.main()
