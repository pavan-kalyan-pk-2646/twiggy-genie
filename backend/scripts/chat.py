"""Talk to Genie from a terminal:  python -m scripts.chat --diet veg --allergens peanuts --budget 500"""
from __future__ import annotations

import argparse
import sys
from decimal import Decimal

from app.agent.orchestrator import run_turn
from app.db import session_scope
from app.services.users import create_eval_user


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # rupee signs on Windows consoles
    ap = argparse.ArgumentParser()
    ap.add_argument("--diet", default="nonveg")
    ap.add_argument("--allergens", default="")
    ap.add_argument("--city", default="Hyderabad")
    ap.add_argument("--budget", type=Decimal)
    ap.add_argument("--demo", action="store_true", help="include the demo kitchens, which evaluator accounts normally do not see")
    ap.add_argument("say", nargs="*", help="messages to send; leave empty to type")
    a = ap.parse_args()
    with session_scope() as s:
        user, _ = create_eval_user(s, diet=a.diet, allergens=[x for x in a.allergens.split(",") if x], city=a.city, budget=a.budget)
        user.is_eval = not a.demo
        uid = user.id
    cid, queue = None, list(a.say)
    while True:
        try:
            msg = queue.pop(0) if queue else (input("\nyou> ") if not a.say else "")
        except EOFError:
            return
        if not msg:
            return
        if a.say:
            print(f"\nyou> {msg}")
        for ev, d in run_turn(uid, msg, cid):
            if ev == "conversation":
                cid = d["conversation_id"]
            elif ev == "tool_end":
                print(f"  [{d['name']}] {'ok' if d['ok'] else d['error_code']}: {d['summary']}")
            elif ev == "done":
                print("genie>", d["text"])
            elif ev == "error":
                print("error>", d)


if __name__ == "__main__":
    main()
