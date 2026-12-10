"""Command-line chat interface (Member 4).

    python -m sip_assistant                    # new session
    python -m sip_assistant --session demo1    # resume / name a session
    python -m sip_assistant --reset-data       # restore the mock SIP store from data/seed_sips.json
    python -m sip_assistant --debug            # show intent, entities and action per turn

In-chat commands: /state  /debug  /reset  /quit
"""
from __future__ import annotations

import argparse
import json
import sys

from .assistant import SIPAssistant
from .response import templates as T
from .services import SIPService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SIP Goal Planning Assistant (Group 156)")
    parser.add_argument("--session", help="session id to create or resume")
    parser.add_argument("--reset-data", action="store_true", help="reset the mock SIP store to seed data")
    parser.add_argument("--debug", action="store_true", help="print NLU and policy details per turn")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # ₹ symbol on Windows consoles

    if args.reset_data:
        SIPService().reset()
        print("[mock SIP store reset to seed data]")

    bot = SIPAssistant(session_id=args.session)
    debug = args.debug
    print(f"[session: {bot.session_id}]  type /quit to exit, /state to inspect the dialogue state\n")
    if bot.state.turn == 0:
        print("Assistant:", T.GREETING, "\n")

    while True:
        try:
            user = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user:
            continue
        if user in ("/quit", "/exit"):
            break
        if user == "/state":
            s = bot.state.to_dict()
            s.pop("history", None)
            print(json.dumps(s, indent=2, ensure_ascii=False))
            continue
        if user == "/debug":
            debug = not debug
            print(f"[debug {'on' if debug else 'off'}]")
            continue
        if user == "/reset":
            bot.reset()
            print("[state cleared]")
            continue
        reply = bot.respond(user)
        if debug:
            print(f"  [intent={reply.intent} ({reply.confidence:.2f}) entities={reply.entities} "
                  f"action={reply.action} latency={reply.latency_ms:.1f} ms]")
        print("Assistant:", reply.text, "\n")
        if reply.action == "close":
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
