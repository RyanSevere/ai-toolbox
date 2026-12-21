#!/usr/bin/env python3
################################################################################
# File: test_activity.py
# Path: {PROJECT_ROOT}/tests/test_activity.py
# Created by: Ryan Severe
# Created: 2026-12-21
# Last Updated: 2026-12-21
# Description: Tests for activity.py, the command that tells a service what a
#              workstream is working on, and for hooks/activity, the Claude Code
#              hook that keeps it current. Both run against a local test server
#              on this machine; every name, address and token is made up.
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
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import activity  # noqa: E402

EXERCISES = ["activity.py", "hooks/**"]
HOOKS = ROOT / "hooks"
TOKEN = "fake-fake-fake-fake"
URL_VAR = "AGENT_ACTIVITY_URL"
TOKEN_VAR = "AGENT_ACTIVITY_TOKEN"
MAP = {"products": [
    {"key": "alpha", "name": "Alpha Suite",
     "components": [{"id": "c1", "name": "Parser"}, {"id": "c2", "name": "Renderer"}],
     "capabilities": [{"name": "Reads files", "component": "c1"},
                      {"name": "Draws pages", "component": "c2"}]},
    {"key": "beta", "name": "Beta Tools", "components": [], "capabilities": []}]}


class Service:
    """A test server on this machine. `respond(request)` returns (status, body[, headers]); a
    bytes body is sent as it is, anything else as JSON. Every request is kept in `requests`."""

    def __init__(self, respond=None):
        self.requests: list[dict] = []
        self.respond = respond or (lambda request: (200, {"ok": True}))
        self.release = threading.Event()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def serve(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw) if raw else None
                except ValueError:
                    body = raw
                request = {"method": self.command, "path": self.path, "body": body,
                           "auth": self.headers.get("Authorization")}
                outer.requests.append(request)
                answer = outer.respond(request)
                status, payload = answer[0], answer[1]
                extra = answer[2] if len(answer) > 2 else {}
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for key, value in extra.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = serve

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/activity"

    def stop(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


def refusing_name(request):
    return 422, {"error": "unknown component", "field": "component",
                 "nearest": [{"value": "c2", "name": "Renderer"},
                             {"value": "c1", "name": "Parser"}]}


class CommandCase(unittest.TestCase):
    def setUp(self):
        self.service = self.start()
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)

    def start(self, respond=None) -> Service:
        service = Service(respond)
        self.addCleanup(service.stop)
        return service

    def run_command(self, *argv: str, **env) -> tuple[int, str, str]:
        """Run main() in this process with the service's address and a made-up token, unless
        env names others; a value of None removes the variable."""
        values = {URL_VAR: self.service.url, TOKEN_VAR: TOKEN, "CLAUDE_CODE_SESSION_ID": None}
        values.update(env)
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = activity.main(list(argv))
            except SystemExit as exit_:
                code = exit_.code
        return code, out.getvalue(), err.getvalue()


class Sends(CommandCase):
    """Done when: each command sends what the table says."""

    def only_request(self) -> dict:
        self.assertEqual(len(self.service.requests), 1)
        return self.service.requests[0]

    def test_list_reads_the_map_with_the_token_and_prints_the_products(self):
        self.service.respond = lambda request: (200, MAP)
        code, out, err = self.run_command("list")
        self.assertEqual((code, err), (0, ""))
        request = self.only_request()
        self.assertEqual((request["method"], request["path"], request["auth"]),
                         ("GET", "/activity/map", f"Bearer {TOKEN}"))
        for text in ("alpha", "Alpha Suite", "beta", "Beta Tools"):
            self.assertIn(text, out)

    def test_list_adds_map_to_an_address_with_a_trailing_slash(self):
        self.service.respond = lambda request: (200, MAP)
        self.run_command("list", **{URL_VAR: self.service.url + "/"})
        self.assertEqual(self.only_request()["path"], "/activity/map")

    def test_list_for_a_product_prints_its_components_and_capabilities(self):
        self.service.respond = lambda request: (200, MAP)
        code, out, _ = self.run_command("list", "--product", "alpha")
        self.assertEqual(code, 0)
        for text in ("c1", "Parser", "c2", "Renderer", "Reads files", "Draws pages"):
            self.assertIn(text, out)
        self.assertNotIn("Beta Tools", out)

    def test_list_for_an_unknown_product_exits_1_naming_the_keys(self):
        self.service.respond = lambda request: (200, MAP)
        code, _, err = self.run_command("list", "--product", "gamma")
        self.assertEqual(code, 1)
        self.assertIn("alpha", err)
        self.assertIn("beta", err)

    def test_set_posts_the_workstream_product_component_and_capability(self):
        code, _, err = self.run_command("set", "--workstream", "ws one", "--product", "alpha",
                                        "--component", "c1", "--capability", "Reads files",
                                        "--session", "s-1")
        self.assertEqual((code, err), (0, ""))
        request = self.only_request()
        self.assertEqual((request["method"], request["path"], request["auth"]),
                         ("POST", "/activity", f"Bearer {TOKEN}"))
        self.assertEqual(request["body"], {
            "workstream": "ws one", "session": "s-1", "action": "set", "product": "alpha",
            "component": "c1", "capability": "Reads files"})

    def test_set_without_a_capability_sends_it_as_null(self):
        self.run_command("set", "--workstream", "w", "--product", "alpha", "--component", "c1")
        body = self.only_request()["body"]
        self.assertIn("capability", body)
        self.assertIsNone(body["capability"])

    def test_set_other_sends_other_alone(self):
        code, _, _ = self.run_command("set", "--workstream", "w", "--other", "--session", "s")
        self.assertEqual(code, 0)
        self.assertEqual(self.only_request()["body"],
                         {"workstream": "w", "session": "s", "action": "set", "other": True})

    def test_tangent_takes_the_arguments_of_set_and_names_itself(self):
        self.run_command("tangent", "--workstream", "w", "--product", "alpha",
                         "--component", "c2", "--capability", "Draws pages", "--session", "s")
        self.assertEqual(self.only_request()["body"], {
            "workstream": "w", "session": "s", "action": "tangent", "product": "alpha",
            "component": "c2", "capability": "Draws pages"})

    def test_tangent_other_sends_other_alone(self):
        self.run_command("tangent", "--workstream", "w", "--other", "--session", "s")
        self.assertEqual(self.only_request()["body"],
                         {"workstream": "w", "session": "s", "action": "tangent", "other": True})

    def test_back_and_clear_send_only_the_workstream_the_session_and_the_action(self):
        for action in ("back", "clear"):
            with self.subTest(action=action):
                self.service.requests.clear()
                code, _, _ = self.run_command(action, "--workstream", "w", "--session", "s")
                self.assertEqual(code, 0)
                self.assertEqual(self.only_request()["body"],
                                 {"workstream": "w", "session": "s", "action": action})

    def test_the_hooks_actions_send_turn_start_and_turn_end_with_then(self):
        self.run_command("turn-start", "--workstream", "w", "--session", "s")
        self.assertEqual(self.only_request()["body"],
                         {"workstream": "w", "session": "s", "action": "turn-start"})
        for then in ("idle", "waiting", "over"):
            with self.subTest(then=then):
                self.service.requests.clear()
                code, _, _ = self.run_command("turn-end", "--workstream", "w", "--then", then,
                                              "--session", "s")
                self.assertEqual(code, 0)
                self.assertEqual(self.only_request()["body"], {
                    "workstream": "w", "session": "s", "action": "turn-end", "then": then})

    def test_turn_end_refuses_a_then_the_service_does_not_know(self):
        code, _, _ = self.run_command("turn-end", "--workstream", "w", "--then", "later")
        self.assertEqual(code, 2)
        self.assertEqual(self.service.requests, [])

    def test_the_help_says_turn_start_and_turn_end_are_the_hooks(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            activity.main(["--help"])
        text = out.getvalue()
        self.assertIn("turn-start", text)
        self.assertIn("hook", text)

    def test_a_set_with_neither_a_component_nor_other_is_a_usage_error(self):
        for argv in (("set", "--workstream", "w"),
                     ("set", "--workstream", "w", "--product", "alpha"),
                     ("set", "--workstream", "w", "--component", "c1"),
                     ("set", "--workstream", "w", "--other", "--product", "alpha"),
                     ("set", "--workstream", "w", "--other", "--capability", "x"),
                     ("set", "--product", "alpha", "--component", "c1")):
            with self.subTest(argv=argv):
                code, _, err = self.run_command(*argv)
                self.assertEqual(code, 2)
                self.assertTrue(err.strip())
        self.assertEqual(self.service.requests, [])

    def test_a_workstream_name_that_starts_with_a_dash_is_a_name(self):
        code, _, _ = self.run_command("clear", "--workstream=-odd - name", "--session", "s")
        self.assertEqual(code, 0)
        self.assertEqual(self.only_request()["body"]["workstream"], "-odd - name")

    def test_it_runs_as_a_script_and_exits_with_its_code(self):
        ran = subprocess.run(
            [sys.executable, "-B", str(ROOT / "activity.py"), "clear", "--workstream", "w"],
            env={**os.environ, URL_VAR: self.service.url, TOKEN_VAR: TOKEN},
            capture_output=True, text=True, timeout=20)
        self.assertEqual((ran.returncode, ran.stdout.count(TOKEN)), (0, 0))
        self.assertEqual(self.only_request()["body"]["action"], "clear")


class UnencodableNames(CommandCase):
    """Done when: a name the output's code page cannot hold is shown, not a traceback."""

    def run_process(self, *argv: str) -> subprocess.CompletedProcess:
        env = {**os.environ, URL_VAR: self.service.url, TOKEN_VAR: TOKEN,
               "PYTHONIOENCODING": "cp1252"}
        return subprocess.run([sys.executable, "-B", str(ROOT / "activity.py"), *argv],
                              env=env, capture_output=True, timeout=20)

    def test_list_with_an_arrow_in_a_name_exits_0_with_no_traceback(self):
        self.service.respond = lambda request: (200, {"products": [
            {"key": "alpha", "name": "Alpha \u2192 Suite", "components": [],
             "capabilities": []}]})
        ran = self.run_process("list")
        self.assertEqual((ran.returncode, ran.stderr), (0, b""))
        self.assertIn(b"alpha", ran.stdout)

    def test_a_refusal_naming_an_arrow_exits_1_with_no_traceback(self):
        self.service.respond = lambda request: (422, {
            "error": "unknown component", "field": "component",
            "nearest": [{"value": "c2", "name": "Render \u2192 Pages"}]})
        ran = self.run_process("set", "--workstream", "w", "--product", "alpha",
                               "--component", "cc")
        self.assertEqual(ran.returncode, 1, ran.stderr)
        self.assertNotIn(b"Traceback", ran.stderr)
        self.assertIn(b"c2", ran.stderr)


class Refusals(CommandCase):
    """Done when: a refused name prints the matches and exits 1."""

    def test_a_refused_name_prints_the_nearest_matches_and_exits_1(self):
        self.service.respond = refusing_name
        code, out, err = self.run_command("set", "--workstream", "w", "--product", "alpha",
                                          "--component", "cc")
        self.assertEqual(code, 1)
        text = out + err
        for shown in ("unknown component", "component", "c2", "Renderer", "c1", "Parser"):
            self.assertIn(shown, text)

    def test_tangent_refused_the_same_way(self):
        self.service.respond = refusing_name
        code, out, err = self.run_command("tangent", "--workstream", "w", "--product", "alpha",
                                          "--component", "cc")
        self.assertEqual(code, 1)
        self.assertIn("Renderer", out + err)

    def test_a_422_with_no_matches_still_exits_1(self):
        self.service.respond = lambda request: (422, {"error": "unknown product",
                                                      "field": "product", "nearest": []})
        code, out, err = self.run_command("set", "--workstream", "w", "--product", "zz",
                                          "--component", "c1")
        self.assertEqual(code, 1)
        self.assertIn("unknown product", out + err)

    def test_a_404_on_turn_start_exits_3_and_nothing_else_does(self):
        self.service.respond = lambda request: (404, {"error": "no such workstream"})
        code, _, err = self.run_command("turn-start", "--workstream", "w")
        self.assertEqual(code, 3)
        self.assertIn("no such workstream", err)
        for argv in (("tangent", "--workstream", "w", "--other"), ("back", "--workstream", "w"),
                     ("turn-end", "--workstream", "w", "--then", "idle")):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_command(*argv)[0], 1)

    def test_other_refusals_exit_1_with_the_service_text(self):
        for status in (400, 401, 409, 503):
            with self.subTest(status=status):
                self.service.respond = lambda request, s=status: (s, {"error": f"refused {s}"})
                code, out, err = self.run_command("clear", "--workstream", "w")
                self.assertEqual(code, 1)
                self.assertIn(f"refused {status}", out + err)

    def test_a_refused_list_exits_1(self):
        self.service.respond = lambda request: (401, {"error": "bad token"})
        code, _, err = self.run_command("list")
        self.assertEqual(code, 1)
        self.assertIn("bad token", err)


class Failures(CommandCase):
    """Done when: a service that does not answer, or answers with something other than JSON,
    is a failure and never reads as sent."""

    def test_a_service_that_does_not_answer_in_time_is_a_failure(self):
        self.service.respond = lambda request: (self.service.release.wait(5), (200, {"ok": True}))[1]
        started = time.monotonic()
        with mock.patch.object(activity, "TIMEOUT", 0.3):
            code, out, err = self.run_command("clear", "--workstream", "w")
        self.assertLess(time.monotonic() - started, 4)
        self.assertEqual((code, out), (1, ""))
        self.assertTrue(err.strip())

    def test_the_limit_is_three_seconds(self):
        self.assertEqual(activity.TIMEOUT, 3)

    def test_an_answer_that_is_not_json_is_a_failure(self):
        self.service.respond = lambda request: (200, b"<html>ok</html>")
        code, out, _ = self.run_command("clear", "--workstream", "w")
        self.assertEqual((code, out), (1, ""))

    def test_a_json_answer_that_is_not_ok_is_a_failure(self):
        for body in ({"ok": False}, {}, [], "ok", {"ok": "yes"}):
            with self.subTest(body=body):
                self.service.respond = lambda request, b=body: (200, b)
                self.assertEqual(self.run_command("clear", "--workstream", "w")[0], 1)

    def test_a_map_that_is_not_a_map_is_a_failure(self):
        for body in ({"products": "x"}, {}, [], {"products": [{"name": "no key"}]}):
            with self.subTest(body=body):
                self.service.respond = lambda request, b=body: (200, b)
                self.assertEqual(self.run_command("list")[0], 1)

    def test_a_refusal_that_is_not_json_is_still_a_failure(self):
        self.service.respond = lambda request: (503, b"upstream down")
        self.assertEqual(self.run_command("clear", "--workstream", "w")[0], 1)

    def test_a_redirect_is_not_followed(self):
        other = self.start()
        self.service.respond = lambda request: (302, {}, {"Location": other.url})
        code, _, _ = self.run_command("clear", "--workstream", "w")
        self.assertEqual(code, 1)
        self.assertEqual(other.requests, [])

    def test_a_service_that_is_down_is_a_failure(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        code, _, err = self.run_command("clear", "--workstream", "w",
                                        **{URL_VAR: f"http://127.0.0.1:{port}/x"})
        self.assertEqual(code, 1)
        self.assertTrue(err.strip())


class Setup(CommandCase):
    """The two variables, and the address rule."""

    def test_with_neither_variable_it_says_the_feature_is_not_set_up(self):
        code, out, err = self.run_command("clear", "--workstream", "w",
                                          **{URL_VAR: None, TOKEN_VAR: None})
        self.assertEqual(code, 2)
        self.assertIn("not set up", out + err)
        self.assertEqual(self.service.requests, [])

    def test_with_one_variable_it_names_the_missing_one(self):
        code, _, err = self.run_command("clear", "--workstream", "w", **{TOKEN_VAR: None})
        self.assertEqual(code, 2)
        self.assertIn(TOKEN_VAR, err)
        self.assertNotIn(URL_VAR, err)
        code, _, err = self.run_command("clear", "--workstream", "w", **{URL_VAR: None})
        self.assertEqual(code, 2)
        self.assertIn(URL_VAR, err)
        self.assertNotIn(TOKEN_VAR, err)
        self.assertEqual(self.service.requests, [])

    def test_an_empty_variable_counts_as_missing(self):
        code, _, err = self.run_command("clear", "--workstream", "w", **{TOKEN_VAR: " "})
        self.assertEqual(code, 2)
        self.assertIn(TOKEN_VAR, err)

    def test_list_needs_the_variables_too(self):
        code, _, err = self.run_command("list", **{URL_VAR: None, TOKEN_VAR: None})
        self.assertEqual(code, 2)
        self.assertIn("not set up", err)

    def test_an_address_that_is_neither_https_nor_this_machine_is_refused(self):
        for url in ("http://example.com/a", "http://192.0.2.7/a", "ftp://127.0.0.1/a",
                    "127.0.0.1:80/a", "http://127.0.0.1.example.com/a", "https:///a"):
            with self.subTest(url=url):
                code, out, err = self.run_command("clear", "--workstream", "w", **{URL_VAR: url})
                self.assertEqual(code, 2)
                self.assertNotIn(url, out + err)

    def test_https_is_accepted_and_reaches_the_network(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        code, _, _ = self.run_command("clear", "--workstream", "w",
                                      **{URL_VAR: f"https://127.0.0.1:{port}/a"})
        self.assertEqual(code, 1)

    def test_this_machine_by_name_or_by_either_address_is_accepted(self):
        for url in ("http://localhost:9/a", "http://127.0.0.1:9/a", "http://[::1]:9/a"):
            with self.subTest(url=url):
                code, _, _ = self.run_command("clear", "--workstream", "w", **{URL_VAR: url})
                self.assertEqual(code, 1, "it tried, and the nothing there refused")


class Session(CommandCase):
    """Done when: the session id goes where there is one, and null where there is none."""

    def session_sent(self, *argv: str, **env) -> object:
        self.service.requests.clear()
        self.run_command("clear", "--workstream", "w", *argv, **env)
        return self.service.requests[0]["body"]["session"]

    def test_the_flag_is_sent(self):
        self.assertEqual(self.session_sent("--session", "from-flag"), "from-flag")

    def test_the_environment_is_the_fallback(self):
        self.assertEqual(self.session_sent(CLAUDE_CODE_SESSION_ID="from-env"), "from-env")

    def test_the_flag_wins_over_the_environment(self):
        self.assertEqual(self.session_sent("--session", "from-flag",
                                           CLAUDE_CODE_SESSION_ID="from-env"), "from-flag")

    def test_with_neither_it_is_null_and_the_key_is_there(self):
        self.assertIsNone(self.session_sent())
        self.assertIn("session", self.service.requests[0]["body"])

    def test_an_empty_session_is_null(self):
        self.assertIsNone(self.session_sent("--session", ""))
        self.assertIsNone(self.session_sent(CLAUDE_CODE_SESSION_ID=""))


class Quiet(CommandCase):
    """Done when: neither the address nor the token appears in any output."""

    def scenarios(self):
        """(label, service behaviour, argv, env) across every way the command can end."""
        ws = ("--workstream", "w")
        yield "sent", lambda r: (200, {"ok": True}), ("clear", *ws), {}
        yield "map", lambda r: (200, MAP), ("list",), {}
        yield "product", lambda r: (200, MAP), ("list", "--product", "alpha"), {}
        yield "refused", refusing_name, ("set", *ws, "--product", "a", "--component", "x"), {}
        yield "404", lambda r: (404, {"error": "gone"}), ("turn-start", *ws), {}
        yield "503", lambda r: (503, {"error": "down"}), ("clear", *ws), {}
        yield "not json", lambda r: (200, b"not json"), ("clear", *ws), {}
        yield "unset", lambda r: (200, {}), ("clear", *ws), {URL_VAR: None, TOKEN_VAR: None}
        yield "half set", lambda r: (200, {}), ("clear", *ws), {TOKEN_VAR: None}
        yield "bad address", lambda r: (200, {}), ("clear", *ws), {URL_VAR: "http://example.com/s"}
        yield "echo", (lambda r: (400, {"error": f"bad {TOKEN} at {self.service.url}"})), \
            ("clear", *ws), {}
        yield "echo field", (lambda r: (422, {"error": "x", "field": TOKEN,
                                              "nearest": [{"value": self.service.url,
                                                           "name": TOKEN}]})), \
            ("set", *ws, "--other"), {}

    def test_no_output_names_the_address_or_the_token(self):
        for label, respond, argv, env in self.scenarios():
            with self.subTest(case=label):
                self.service.respond = respond
                address = env.get(URL_VAR) or self.service.url
                port = str(self.service.server.server_address[1])
                code, out, err = self.run_command(*argv, **env)
                for secret in (TOKEN, address, self.service.url, port, "127.0.0.1"):
                    self.assertNotIn(secret, out + err, f"{label}: exit {code}")

    def test_a_connection_failure_does_not_name_the_address(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        url = f"http://127.0.0.1:{port}/hidden-path"
        _, out, err = self.run_command("clear", "--workstream", "w", **{URL_VAR: url})
        for secret in (TOKEN, url, "hidden-path", str(port)):
            self.assertNotIn(secret, out + err)


# ---------------------------------------------------------------------------------------------
# The hook
# ---------------------------------------------------------------------------------------------

WS = "alpha work"


class HookCase(unittest.TestCase):
    """The hook, run as Claude Code runs it: a process fed a payload on stdin, in a tree laid
    out as a render lays it out, with the command under .github/scripts/."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        hooks = self.repo / ".claude" / "hooks"
        for name in ("activity", "title-prefix", "lib"):
            shutil.copytree(HOOKS / name, hooks / name,
                            ignore=shutil.ignore_patterns("__pycache__", "hook.yaml"))
        (self.repo / ".github" / "scripts").mkdir(parents=True)
        shutil.copy(ROOT / "activity.py", self.repo / ".github" / "scripts" / "activity.py")
        self.hook = hooks / "activity" / "hook.py"
        self.service = Service()
        self.addCleanup(self.service.stop)

    def transcript(self, *titles: tuple[str, str]) -> Path:
        lines = [json.dumps({"type": "user", "message": {"content": "PRIVATE-CHAT-TEXT"}})]
        for session_id, title in titles:
            block = {"type": "tool_use", "name": "mcp__ccd_session_mgmt__set_session_title",
                     "input": {"session_id": session_id, "title": title}}
            lines.append(json.dumps({"type": "assistant", "message": {"content": [block]}}))
        path = self.tmp / "t.jsonl"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def env(self, **extra) -> dict:
        env = {key: value for key, value in os.environ.items()
               if key not in (URL_VAR, TOKEN_VAR, "AI_TOOLBOX_HOOKS", "CLAUDE_CODE_SESSION_ID")}
        env.update({URL_VAR: self.service.url, TOKEN_VAR: TOKEN})
        for key, value in extra.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def fire(self, event: str, title: str | None = f"working - {WS}", session_id="sess-1",
             payload: dict | None = None, raw: bytes | None = None, **env
             ) -> tuple[int, str, str]:
        """Run the hook for a hook_event_name, with a transcript whose latest title is `title`
        (none: a transcript with no title). Returns exit code, stdout and stderr."""
        body = {"hook_event_name": event, "session_id": session_id,
                "transcript_path": str(self.transcript(*([("self", title)] if title else []))),
                "last_assistant_message": "Done."}
        body.update(payload or {})
        ran = subprocess.run([sys.executable, "-B", str(self.hook), "--tool", "claude"],
                             input=raw if raw is not None else json.dumps(body).encode(),
                             env=self.env(**env), capture_output=True, timeout=30)
        return (ran.returncode, ran.stdout.decode("utf-8", "replace"),
                ran.stderr.decode("utf-8", "replace"))

    def bodies(self) -> list[dict]:
        return [request["body"] for request in self.service.requests]

    def assert_one_line(self, text: str):
        self.assertEqual(len(text.strip().splitlines()), 1, text)


class HookSpec(unittest.TestCase):
    def setUp(self):
        self.spec = yaml.safe_load((HOOKS / "activity" / "hook.yaml").read_text(encoding="utf-8"))

    def test_it_listens_for_the_five_events_on_claude_code_only(self):
        self.assertEqual(sorted(self.spec["event"]), sorted(
            ["turn.start", "turn.end", "turn.interrupted", "turn.failed", "session.end"]))
        self.assertEqual(self.spec["tools"], ["claude"])
        self.assertEqual(self.spec["kind"], "observer")

    def test_it_sets_a_timeout_because_session_end_allows_little(self):
        self.assertIsInstance(self.spec["timeout"], int)
        self.assertGreaterEqual(self.spec["timeout"], 5)

    def test_it_runs_its_own_script(self):
        self.assertEqual(self.spec["run"][:2], ["{python}", "{hooks}/activity/hook.py"])


class HookActions(HookCase):
    """Done when: the hook sends the right action for each event and prefix."""

    def sent(self, event: str, title: str) -> dict:
        self.service.requests.clear()
        code, out, err = self.fire(event, title)
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(len(self.service.requests), 1, f"{event} {title}")
        return self.bodies()[0]

    def test_a_turn_starting_sends_turn_start_with_the_name_and_the_session(self):
        self.assertEqual(self.sent("UserPromptSubmit", f"working - {WS}"),
                         {"workstream": WS, "session": "sess-1", "action": "turn-start"})

    def test_a_turn_finishing_sends_turn_end_with_then_from_the_prefix(self):
        for prefix, then in (("needs you", "idle"), ("working", "idle"),
                             ("holding pending desk", "idle"), ("overnight soak", "idle"),
                             ("pending fix-it", "idle"),
                             ("pending push", "waiting"), ("pending workers", "waiting"),
                             ("pending ci", "waiting"), ("pending task", "waiting"),
                             ("complete", "over"), ("parked until Friday", "over")):
            with self.subTest(prefix=prefix):
                self.assertEqual(self.sent("Stop", f"{prefix} - {WS}"), {
                    "workstream": WS, "session": "sess-1", "action": "turn-end", "then": then})

    def test_an_interrupt_is_idle_whatever_the_prefix(self):
        for prefix in ("pending push", "complete", "needs you"):
            with self.subTest(prefix=prefix):
                self.assertEqual(self.sent("Interrupt", f"{prefix} - {WS}")["then"], "idle")
                self.assertEqual(self.bodies()[0]["action"], "turn-end")

    def test_a_failure_is_idle_whatever_the_prefix(self):
        for prefix in ("pending push", "complete", "working"):
            with self.subTest(prefix=prefix):
                body = self.sent("StopFailure", f"{prefix} - {WS}")
                self.assertEqual((body["action"], body["then"]), ("turn-end", "idle"))

    def test_a_session_ending_is_over_whatever_the_prefix(self):
        for prefix in ("needs you", "pending push", "working", "complete"):
            with self.subTest(prefix=prefix):
                body = self.sent("SessionEnd", f"{prefix} - {WS}")
                self.assertEqual((body["action"], body["then"]), ("turn-end", "over"))

    def test_a_second_separator_stays_in_the_name(self):
        self.assertEqual(self.sent("UserPromptSubmit", "working - alpha - beta - gamma")[
            "workstream"], "alpha - beta - gamma")

    def test_the_latest_title_of_this_session_is_the_one_used(self):
        path = self.transcript(("self", "working - first"), ("other", "working - not me"),
                               ("self", "pending ci - second"))
        body = {"hook_event_name": "Stop", "session_id": "sess-1",
                "transcript_path": str(path)}
        subprocess.run([sys.executable, "-B", str(self.hook), "--tool", "claude"],
                       input=json.dumps(body).encode(), env=self.env(), capture_output=True,
                       timeout=30)
        self.assertEqual(self.bodies(), [{"workstream": "second", "session": "sess-1",
                                          "action": "turn-end", "then": "waiting"}])

    def test_the_session_is_the_payloads_not_the_environments(self):
        self.fire("UserPromptSubmit", session_id="from-payload",
                  CLAUDE_CODE_SESSION_ID="from-env")
        self.assertEqual(self.bodies()[0]["session"], "from-payload")

    def test_a_payload_with_no_session_id_falls_back_to_the_environment(self):
        self.fire("UserPromptSubmit", session_id=None, CLAUDE_CODE_SESSION_ID="from-env")
        self.assertEqual(self.bodies()[0]["session"], "from-env")

    def test_a_vocabulary_of_a_profile_decides_the_then(self):
        prefixes = self.repo / ".claude" / "hooks" / "title-prefix" / "prefixes.yaml"
        prefixes.write_text(yaml.safe_dump({"prefixes": [
            {"prefix": "away", "rule": "unchecked", "activity": "over"},
            {"label": "blocked <x>", "pattern": "blocked .+", "rule": "ask",
             "activity": "waiting"}]}), encoding="utf-8")
        self.assertEqual(self.sent("Stop", f"away - {WS}")["then"], "over")
        self.assertEqual(self.sent("Stop", f"blocked on it - {WS}")["then"], "waiting")
        self.service.requests.clear()
        self.fire("Stop", f"complete - {WS}")
        self.assertEqual(self.bodies(), [], "complete is not in this profile's list")


class HookSilent(HookCase):
    """Done when: nothing is sent for a session that is not a workstream."""

    def test_a_title_that_is_not_a_workstream_sends_nothing_and_says_nothing(self):
        for title in ("working", "working - ", "working -", "working-alpha", "working  -  ",
                      "unlisted - alpha", "Alpha - beta", " - alpha", "- alpha"):
            with self.subTest(title=title):
                for event in ("UserPromptSubmit", "Stop", "Interrupt", "StopFailure",
                              "SessionEnd"):
                    self.assertEqual(self.fire(event, title), (0, "", ""), event)
        self.assertEqual(self.service.requests, [])

    def test_a_session_with_no_title_yet_sends_nothing(self):
        self.assertEqual(self.fire("UserPromptSubmit", None), (0, "", ""))
        self.assertEqual(self.service.requests, [])

    def test_only_the_titles_of_this_session_count(self):
        path = self.transcript(("someone-else", f"working - {WS}"))
        body = {"hook_event_name": "Stop", "session_id": "s", "transcript_path": str(path)}
        ran = subprocess.run([sys.executable, "-B", str(self.hook)], capture_output=True,
                             input=json.dumps(body).encode(), env=self.env(), timeout=30)
        self.assertEqual((ran.returncode, ran.stderr), (0, b""))
        self.assertEqual(self.service.requests, [])

    def test_neither_variable_set_is_silent_and_sends_nothing(self):
        for event in ("UserPromptSubmit", "Stop", "SessionEnd"):
            with self.subTest(event=event):
                self.assertEqual(self.fire(event, **{URL_VAR: None, TOKEN_VAR: None}),
                                 (0, "", ""))
        self.assertEqual(self.service.requests, [])

    def test_the_off_switch_sends_nothing(self):
        self.assertEqual(self.fire("UserPromptSubmit", AI_TOOLBOX_HOOKS="off"), (0, "", ""))
        self.assertEqual(self.service.requests, [])

    def test_an_event_it_does_not_know_sends_nothing(self):
        code, out, err = self.fire("PreToolUse")
        self.assertEqual((code, out), (0, ""))
        self.assert_one_line(err)
        self.assertEqual(self.service.requests, [])

    def test_a_payload_with_no_event_name_sends_nothing_and_says_so_once(self):
        code, out, err = self.fire("x", payload={"hook_event_name": None})
        self.assertEqual((code, out), (0, ""))
        self.assert_one_line(err)
        self.assertEqual(self.service.requests, [])

    def test_a_payload_that_cannot_be_read_sends_nothing_and_says_so_once(self):
        for raw in (b"not json", b"[1, 2]", b"", b"\xff\xfe\x00"):
            with self.subTest(raw=raw):
                code, out, err = self.fire("x", raw=raw)
                self.assertEqual((code, out), (0, ""))
                self.assert_one_line(err)
        self.assertEqual(self.service.requests, [])

    def test_a_transcript_that_cannot_be_read_sends_nothing_and_says_so_once(self):
        for payload in ({"transcript_path": str(self.tmp / "missing.jsonl")},
                        {"transcript_path": None}, {"transcript_path": ""},
                        {"transcript_path": 7}):
            with self.subTest(payload=payload):
                code, out, err = self.fire("UserPromptSubmit", payload=payload)
                self.assertEqual((code, out), (0, ""))
                self.assert_one_line(err)
        self.assertEqual(self.service.requests, [])

    def test_a_vocabulary_that_cannot_be_read_sends_nothing_and_says_so_once(self):
        prefixes = self.repo / ".claude" / "hooks" / "title-prefix" / "prefixes.yaml"
        for text in ("prefixes: [", "nothing: 1\n"):
            with self.subTest(text=text):
                prefixes.write_text(text, encoding="utf-8")
                code, out, err = self.fire("UserPromptSubmit")
                self.assertEqual((code, out), (0, ""))
                self.assert_one_line(err)
        prefixes.unlink()
        code, out, err = self.fire("UserPromptSubmit")
        self.assertEqual((code, out), (0, ""))
        self.assert_one_line(err)
        self.assertEqual(self.service.requests, [])

    def test_a_missing_command_says_so_once_and_exits_0(self):
        (self.repo / ".github" / "scripts" / "activity.py").unlink()
        code, out, err = self.fire("UserPromptSubmit")
        self.assertEqual((code, out), (0, ""))
        self.assert_one_line(err)


class HookNeverBlocks(HookCase):
    """Done when: the hook always exits 0, with the service down, slow or refusing."""

    EVENTS = ("UserPromptSubmit", "Stop", "Interrupt", "StopFailure", "SessionEnd")

    def test_a_service_that_is_down(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        for event in self.EVENTS:
            with self.subTest(event=event):
                code, out, err = self.fire(event, **{URL_VAR: f"http://127.0.0.1:{port}/x"})
                self.assertEqual((code, out), (0, ""))
                self.assert_one_line(err)

    def test_a_service_that_refuses(self):
        for status, body in ((400, {"error": "no"}), (401, {"error": "no"}),
                             (409, {"error": "no"}), (503, {"error": "no"}),
                             (422, {"error": "x", "field": "f", "nearest": []}),
                             (200, b"not json"), (200, {"ok": False}), (302, {})):
            with self.subTest(status=status, body=body):
                self.service.respond = lambda r, s=status, b=body: (s, b)
                for event in self.EVENTS:
                    code, out, err = self.fire(event)
                    self.assertEqual((code, out), (0, ""), event)
                    self.assert_one_line(err)

    def test_a_service_that_does_not_answer_is_given_up_on_after_a_few_seconds(self):
        self.service.respond = lambda r: (self.service.release.wait(8), (200, {"ok": True}))[1]
        started = time.monotonic()
        code, out, err = self.fire("SessionEnd")
        self.assertLess(time.monotonic() - started, 7)
        self.assertEqual((code, out), (0, ""))
        self.assert_one_line(err)

    def test_one_variable_missing_is_one_line_naming_it(self):
        code, out, err = self.fire("UserPromptSubmit", **{TOKEN_VAR: None})
        self.assertEqual((code, out), (0, ""))
        self.assert_one_line(err)
        self.assertIn(TOKEN_VAR, err)
        self.assertEqual(self.service.requests, [])

    def test_the_hook_itself_failing_still_exits_0(self):
        broken = self.repo / ".claude" / "hooks" / "lib" / "titles.py"
        broken.write_text("raise RuntimeError('boom')\n", encoding="utf-8")
        code, out, err = self.fire("UserPromptSubmit")
        self.assertEqual(code, 0)
        self.assertEqual(self.service.requests, [])

    def test_no_output_names_the_address_or_the_token(self):
        self.service.respond = lambda r: (400, {"error": f"bad {TOKEN} {self.service.url}"})
        for event in self.EVENTS:
            code, out, err = self.fire(event)
            for secret in (TOKEN, self.service.url):
                self.assertNotIn(secret, out + err)


class HookSendsOnlyAName(HookCase):
    def test_no_conversation_text_reaches_the_service(self):
        for event in ("UserPromptSubmit", "Stop", "Interrupt", "StopFailure", "SessionEnd"):
            self.fire(event, payload={"prompt": "PRIVATE-CHAT-TEXT",
                                      "last_assistant_message": "PRIVATE-CHAT-TEXT"})
        self.assertEqual(len(self.service.requests), 5)
        self.assertNotIn("PRIVATE-CHAT-TEXT", json.dumps(self.service.requests))
        for body in self.bodies():
            self.assertLessEqual(set(body), {"workstream", "session", "action", "then"})


class HookTurnStartNotKnown(HookCase):
    """When the service does not know the workstream, the session is told how to say."""

    def setUp(self):
        super().setUp()
        self.service.respond = lambda r: (404, {"error": "no such workstream"})

    def test_a_404_on_turn_start_prints_one_line_of_context_naming_the_command(self):
        code, out, err = self.fire("UserPromptSubmit")
        self.assertEqual((code, err), (0, ""))
        self.assert_one_line(out)
        shown = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(shown["hookEventName"], "UserPromptSubmit")
        text = shown["additionalContext"]
        self.assertNotIn("\n", text)
        for part in ("activity.py", "set", WS, "--workstream", "--product", "--component"):
            self.assertIn(part, text)
        for secret in (TOKEN, self.service.url):
            self.assertNotIn(secret, out)

    def test_it_offers_other_for_work_no_map_covers(self):
        _, out, _ = self.fire("UserPromptSubmit")
        self.assertIn("--other", out)

    def test_a_404_on_any_other_event_says_nothing_to_the_session(self):
        for event in ("Stop", "Interrupt", "StopFailure", "SessionEnd"):
            with self.subTest(event=event):
                code, out, err = self.fire(event)
                self.assertEqual((code, out), (0, ""))
                self.assert_one_line(err)

    def test_a_turn_start_that_is_known_prints_nothing(self):
        self.service.respond = lambda r: (200, {"ok": True})
        self.assertEqual(self.fire("UserPromptSubmit"), (0, "", ""))


class HookDecision(unittest.TestCase):
    """The decision and the action, called in this process: which prefix entry a title has."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        sys.path.insert(0, str(HOOKS / "lib"))
        spec = importlib.util.spec_from_file_location("activity_hook", HOOKS / "activity" / "hook.py")
        cls.hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.hook)
        import titles
        cls.entries = titles.load_entries(HOOKS / "title-prefix" / "prefixes.yaml")

    def test_a_title_with_a_prefix_and_a_name_gives_the_name_and_its_entry(self):
        name, entry = self.hook.workstream("pending push - alpha", self.entries)
        self.assertEqual((name, entry["activity"]), ("alpha", "waiting"))

    def test_a_second_separator_stays_in_the_name(self):
        self.assertEqual(self.hook.workstream("working - a - b", self.entries)[0], "a - b")

    def test_a_title_that_is_not_a_workstream_gives_none(self):
        for title in (None, "working", "working - ", "working -", " - alpha", "unlisted - alpha"):
            with self.subTest(title=title):
                self.assertIsNone(self.hook.workstream(title, self.entries))

    def test_the_prefix_and_name_are_read_without_the_entries(self):
        self.assertEqual(self.hook.title_parts("working - alpha"), ("working", "alpha"))
        for title in (None, "working", "working - "):
            with self.subTest(title=title):
                self.assertIsNone(self.hook.title_parts(title))

    def test_actions_for_each_event(self):
        entry = {"activity": "waiting"}
        hook = self.hook
        self.assertEqual(hook.actions("UserPromptSubmit", entry), ["turn-start"])
        self.assertEqual(hook.actions("Stop", entry), ["turn-end", "--then", "waiting"])
        self.assertEqual(hook.actions("Stop", {}), ["turn-end", "--then", "idle"])
        for event in ("Interrupt", "StopFailure"):
            self.assertEqual(hook.actions(event, entry), ["turn-end", "--then", "idle"])
        self.assertEqual(hook.actions("SessionEnd", entry), ["turn-end", "--then", "over"])


if __name__ == "__main__":
    unittest.main()
