#!/usr/bin/env python3
################################################################################
# File: activity.py
# Path: {PROJECT_ROOT}/activity.py
# Created by: Ryan Severe
# Created: 2026-12-21
# Last Updated: 2026-12-21
# Description: Tells a service what a workstream is working on, so an operator
#              with several sessions open can see it without asking. One address,
#              AGENT_ACTIVITY_URL, with a bearer token, AGENT_ACTIVITY_TOKEN,
#              both from the environment; with neither set the feature is not set
#              up and nothing is sent. Neither value is ever printed. Rendered to
#              .github/scripts/activity.py in every repository.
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

import argparse
import http.client
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

URL_VAR = "AGENT_ACTIVITY_URL"
TOKEN_VAR = "AGENT_ACTIVITY_TOKEN"
SESSION_VAR = "CLAUDE_CODE_SESSION_ID"
# Seconds the service has to answer. The hook runs this file for each send, so this is the one
# place the limit is held.
TIMEOUT = 3
# Exits: 1 for a refusal or a failure, 2 for a call or a setup that cannot be sent, and 3 for a
# turn-start the service does not know a workstream for, which nothing else exits with.
EXIT_FAILED = 1
EXIT_SETUP = 2
EXIT_NOT_KNOWN = 3
THIS_MACHINE = ("localhost", "127.0.0.1", "::1")
THEN = ("idle", "waiting", "over")


class Stop(Exception):
    """The command ends here, with this exit code and, when given, one line on stderr."""

    def __init__(self, code: int, message: str = ""):
        super().__init__(message)
        self.code = code
        self.message = message


class Secrets:
    """What must never reach an output: the token and the address, and a service's own echo of
    either."""

    def __init__(self, url: str = "", token: str = ""):
        self.values = sorted({v for v in (url, url.rstrip("/"), token) if v}, key=len,
                             reverse=True)

    def scrub(self, text: object) -> str:
        text = str(text)
        for value in self.values:
            text = text.replace(value, "[hidden]")
        return text


def say(secrets: Secrets, text: object, stream=None) -> None:
    print(secrets.scrub(text), file=stream or sys.stdout)


def complain(secrets: Secrets, text: object) -> None:
    say(secrets, text, sys.stderr)


def settings() -> tuple[str, str]:
    """The address and the token from the environment. Stop(2) naming what is missing."""
    url = os.environ.get(URL_VAR, "").strip()
    token = os.environ.get(TOKEN_VAR, "").strip()
    if not url and not token:
        raise Stop(EXIT_SETUP, f"activity: the feature is not set up: neither {URL_VAR} nor "
                               f"{TOKEN_VAR} is set, so nothing was sent")
    for name, value in ((URL_VAR, url), (TOKEN_VAR, token)):
        if not value:
            raise Stop(EXIT_SETUP, f"activity: {name} is not set, so nothing was sent")
    return url, token


def check_address(url: str) -> str:
    """The address when it is https, or http to this machine. Stop(2) otherwise, without
    repeating the address."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018 - a bad port raises ValueError here, not later
    except ValueError:
        host, parts = None, None
    if parts is not None and host:
        if parts.scheme == "https" or (parts.scheme == "http" and host in THIS_MACHINE):
            return url
    raise Stop(EXIT_SETUP, f"activity: {URL_VAR} must be an https address, or an http address "
                           "on this machine, so nothing was sent")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token to wherever it points, so none is followed."""

    def redirect_request(self, *args, **kwargs):
        return None


def opener_for(url: str) -> urllib.request.OpenerDirector:
    handlers: list = [NoRedirect()]
    if urllib.parse.urlsplit(url).hostname in THIS_MACHINE:
        handlers.insert(0, urllib.request.ProxyHandler({}))  # a proxy cannot reach this machine
    return urllib.request.build_opener(*handlers)


def call(secrets: Secrets, method: str, url: str, token: str, body: dict | None
         ) -> tuple[int, object]:
    """One request. The status and the decoded JSON of the answer. Stop(1) when the service
    cannot be reached, does not answer in time, or answers with something other than JSON."""
    request = urllib.request.Request(
        url, method=method, data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                 **({"Content-Type": "application/json"} if body is not None else {})})
    try:
        try:
            with opener_for(url).open(request, timeout=TIMEOUT) as answer:
                status, raw = answer.status, answer.read()
        except urllib.error.HTTPError as refused:
            status, raw = refused.code, refused.read()
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError) or isinstance(exc, TimeoutError):
            raise Stop(EXIT_FAILED, f"activity: the service did not answer within {TIMEOUT} "
                                    "seconds, so it was not sent") from None
        raise Stop(EXIT_FAILED, f"activity: the service could not be reached "
                                f"({type(reason).__name__}), so it was not sent") from None
    try:
        return status, json.loads(raw.decode("utf-8"))
    except ValueError:
        raise Stop(EXIT_FAILED, f"activity: the service answered {status} with something "
                                "other than JSON, so it was not sent") from None


def refusal(secrets: Secrets, status: int, answer: object) -> int:
    """Print what the service refused and why. The exit code."""
    text = answer.get("error") if isinstance(answer, dict) else None
    complain(secrets, f"activity: the service refused it ({status}): "
                      f"{text if isinstance(text, str) and text else 'no reason given'}")
    if status == 422 and isinstance(answer, dict):
        field = answer.get("field")
        if isinstance(field, str):
            complain(secrets, f"  the name it did not accept is the {field}")
        nearest = answer.get("nearest")
        if isinstance(nearest, list) and nearest:
            complain(secrets, "  the nearest matches, as value then name; send the value:")
            for match in nearest:
                if isinstance(match, dict):
                    complain(secrets, f"    {match.get('value')}    {match.get('name')}")
    return EXIT_FAILED


def run_list(args: argparse.Namespace) -> int:
    url, token = settings()
    secrets = Secrets(url, token)
    url = check_address(url)
    status, answer = call(secrets, "GET", url.rstrip("/") + "/map", token, None)
    if status != 200:
        return refusal(secrets, status, answer)
    products = answer.get("products") if isinstance(answer, dict) else None
    if not isinstance(products, list) or not all(
            isinstance(p, dict) and isinstance(p.get("key"), str) for p in products):
        raise Stop(EXIT_FAILED, "activity: the service's map is not in the shape expected")
    if args.product is None:
        for product in products:
            say(secrets, f"{product['key']}    {product.get('name', '')}")
        return 0
    chosen = next((p for p in products if p["key"] == args.product), None)
    if chosen is None:
        complain(secrets, f"activity: no product with the key {args.product!r}; the keys are: "
                          + ", ".join(p["key"] for p in products))
        return EXIT_FAILED
    say(secrets, f"product {chosen['key']}    {chosen.get('name', '')}")
    say(secrets, "components, as id then name:")
    for component in chosen.get("components") or []:
        say(secrets, f"  {component.get('id')}    {component.get('name')}")
    say(secrets, "capabilities, as name then the component id it belongs to:")
    for capability in chosen.get("capabilities") or []:
        say(secrets, f"  {capability.get('name')}    {capability.get('component')}")
    return 0


def session_id(args: argparse.Namespace) -> str | None:
    value = (args.session or os.environ.get(SESSION_VAR) or "").strip()
    return value or None


def payload(args: argparse.Namespace) -> dict:
    body = {"workstream": args.workstream, "session": session_id(args), "action": args.action}
    if args.action in ("set", "tangent"):
        if args.other:
            body["other"] = True
        else:
            body.update(product=args.product, component=args.component,
                        capability=args.capability)
    elif args.action == "turn-end":
        body["then"] = args.then
    return body


def run_post(args: argparse.Namespace) -> int:
    url, token = settings()
    secrets = Secrets(url, token)
    url = check_address(url)
    status, answer = call(secrets, "POST", url, token, payload(args))
    if status == 404 and args.action == "turn-start":
        refusal(secrets, status, answer)
        return EXIT_NOT_KNOWN
    if status != 200:
        return refusal(secrets, status, answer)
    if not (isinstance(answer, dict) and answer.get("ok") is True):
        raise Stop(EXIT_FAILED, "activity: the service did not confirm it, so it was not sent")
    say(secrets, f"activity: {args.action} sent")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="activity.py",
        description="Tell the activity service what a workstream is working on. Reads "
                    f"{URL_VAR} and {TOKEN_VAR} from the environment; with neither set it does "
                    "nothing and exits 2. turn-start and turn-end are the activity hook's: a "
                    "session does not run them.")
    commands = parser.add_subparsers(dest="action", required=True, metavar="COMMAND")

    def common(sub: argparse.ArgumentParser, workstream: bool = True) -> None:
        if workstream:
            sub.add_argument("--workstream", required=True, metavar="NAME",
                             help="the workstream's name, as its session title has it after "
                                  "the prefix")
        sub.add_argument("--session", default=None, metavar="ID",
                         help=f"the session's id; else {SESSION_VAR}; else none")

    listing = commands.add_parser("list", help="print the products, or one product's "
                                               "components and capabilities")
    listing.add_argument("--product", metavar="KEY")
    common(listing, workstream=False)
    for name, helped in (("set", "say what the workstream works on"),
                         ("tangent", "say the workstream left its main work for this")):
        sub = commands.add_parser(name, help=helped)
        common(sub)
        sub.add_argument("--product", metavar="KEY")
        sub.add_argument("--component", metavar="ID")
        sub.add_argument("--capability", metavar="NAME")
        sub.add_argument("--other", action="store_true",
                         help="the work is on something no map covers")
    for name, helped in (("back", "end the tangent"), ("clear", "remove the workstream")):
        common(commands.add_parser(name, help=helped))
    common(commands.add_parser("turn-start", help="the hook's: a turn has started"))
    ending = commands.add_parser("turn-end", help="the hook's: a turn has finished")
    common(ending)
    ending.add_argument("--then", required=True, choices=THEN,
                        help="what the session does next")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # a name the code page cannot hold is shown as ?
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if args.action != "list" and not args.workstream.strip():
        parser.error("--workstream must not be empty")
    if args.action in ("set", "tangent"):
        if args.other and (args.product or args.component or args.capability):
            parser.error("--other stands alone: leave out --product, --component and "
                         "--capability")
        if not args.other and not (args.product and args.component):
            parser.error("name the work with --product and --component, or say --other")
    try:
        return run_list(args) if args.action == "list" else run_post(args)
    except Stop as stop:
        if stop.message:
            print(stop.message, file=sys.stderr)
        return stop.code


if __name__ == "__main__":
    sys.exit(main())
