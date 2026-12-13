"""Turn a recorded run into a regression test, then run all tests against your agent.

  python gemini_agent.py                                   # record a run first
  python regression.py save no-refund --forbid refund      # save it as a test (the rules = correct behaviour)
  python regression.py run                                 # run all tests (uses the live model)
"""
import argparse
import sys

from flight_recorder import Recorder, run_cases

p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
s = sub.add_parser("save", help="save the last recorded run as a test")
s.add_argument("name")
s.add_argument("--forbid", nargs="*", default=[], help="tool calls that must NOT happen")
s.add_argument("--require", nargs="*", default=[], help="tool calls that MUST happen")
s.add_argument("--contains", nargs="*", default=[], help="text the final answer must contain")
s.add_argument("--not-contains", nargs="*", default=[], help="text the final answer must not contain")
sub.add_parser("run", help="run all saved tests")
a = p.parse_args()

if a.cmd == "save":
    path = Recorder("gemini_trace.json").save_case(a.name, a.forbid, a.require, a.contains, a.not_contains)
    print("Saved test:", path)
else:
    from gemini_agent import agent  # imported here so 'save' works without an API key
    sys.exit(1 if run_cases(agent) else 0)
