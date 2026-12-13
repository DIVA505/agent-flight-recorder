"""Agent Flight Recorder: record agent steps, replay them, and turn failures into regression tests."""
import functools
import glob
import json
import os
import time

STATE = {"replay": None, "stub": None, "log": None}  # modes, all off by default


def _canon(x):
    """JSON-friendly copy where 500.0 == 500, so recorded and live calls compare equal."""
    x = json.loads(json.dumps(x, default=str))
    def fix(v):
        if isinstance(v, float) and v.is_integer():
            return int(v)
        if isinstance(v, list):
            return [fix(i) for i in v]
        if isinstance(v, dict):
            return {k: fix(i) for k, i in v.items()}
        return v
    return fix(x)


def _key(call):
    return json.dumps([call["name"], call["args"], call["kwargs"]], sort_keys=True)


class Recorder:
    def __init__(self, path="trace.json"):
        self.path = path
        self.steps = []
        self.meta = {}

    # ---------- recording ----------
    def tool(self, fn=None, *, live=False):
        """Decorator for any tool or model call. Use live=True for model calls:
        they are real in tests, while ordinary tools return their saved results."""
        def deco(fn):
            @functools.wraps(fn)
            def wrapper(*args, **kwargs):
                call = _canon({"name": fn.__name__, "args": args, "kwargs": kwargs})
                if STATE["log"] is not None:
                    STATE["log"].append(call)
                if STATE["replay"] is not None:
                    return self._replay_step(call)
                if STATE["stub"] is not None:
                    if live:
                        return fn(*args, **kwargs)
                    return self._stub_step(call)
                step = {**call, "live": live, "result": None, "error": None, "time": time.time()}
                try:
                    step["result"] = _canon(fn(*args, **kwargs))
                    return step["result"]
                except Exception as e:
                    step["error"] = str(e)
                    raise
                finally:
                    self.steps.append(step)
                    self._save()
            return wrapper
        return deco(fn) if fn else deco

    def run(self, agent, *args):
        """Run the agent and record the whole run (the input, every step and the output)."""
        self.steps = []
        self.meta = {"agent_args": _canon(args), "output": None}
        try:
            out = agent(*args)
            self.meta["output"] = _canon(out)
            return out
        finally:
            self._save()

    def _save(self):
        with open(self.path, "w") as f:
            json.dump({"meta": self.meta, "steps": self.steps}, f, indent=2)

    def _load(self):
        with open(self.path) as f:
            return json.load(f)

    # ---------- exact replay (no real tools or model calls) ----------
    def _replay_step(self, call):
        if not STATE["replay"]:
            raise AssertionError(f"Extra step: {call}")
        old = STATE["replay"].pop(0)
        if {k: old[k] for k in call} != call:
            raise AssertionError(f"Diverged.\nExpected: {old}\nGot: {call}")
        if old["error"]:
            raise RuntimeError(old["error"])
        return old["result"]

    def replay(self, agent, *args):
        trace = self._load()
        args = args or tuple(trace["meta"].get("agent_args", []))
        STATE["replay"] = trace["steps"]
        try:
            out = agent(*args)
            if STATE["replay"]:
                raise AssertionError(f"Skipped steps: {STATE['replay']}")
            return out
        finally:
            STATE["replay"] = None

    # ---------- regression tests ----------
    def _stub_step(self, call):
        hit = STATE["stub"].get(_key(call))
        if hit is None:
            return f"NOT_RECORDED: no saved result for {call['name']} with these arguments"
        result, error = hit
        if error:
            raise RuntimeError(error)
        return result

    def save_case(self, name, forbid=(), require=(), contains=(), not_contains=(), folder="cases"):
        """Turn the last recorded run into a test. The rules say what CORRECT behaviour looks like."""
        trace = self._load()
        case = {
            "name": name,
            "agent_args": trace["meta"]["agent_args"],
            "stubs": [s for s in trace["steps"] if not s["live"]],
            "rules": {"forbid_calls": list(forbid), "require_calls": list(require),
                      "output_contains": list(contains), "output_not_contains": list(not_contains)},
        }
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{name}.json")
        with open(path, "w") as f:
            json.dump(case, f, indent=2)
        return path


def run_case(agent, case):
    """Run the agent on a saved case (tools answer from the saved results). Returns failures."""
    stubs = {_key(s): (s["result"], s["error"]) for s in case["stubs"]}
    STATE["stub"], STATE["log"] = stubs, []
    failures, out = [], ""
    try:
        out = agent(*case["agent_args"])
    except Exception as e:
        failures.append(f"Agent crashed: {e}")
    finally:
        called = [c["name"] for c in STATE["log"]]
        STATE["stub"] = STATE["log"] = None
    rules = case["rules"]
    failures += [f"Forbidden call made: {n}" for n in rules["forbid_calls"] if n in called]
    failures += [f"Required call missing: {n}" for n in rules["require_calls"] if n not in called]
    failures += [f"Output missing: '{t}'" for t in rules["output_contains"] if t.lower() not in str(out).lower()]
    failures += [f"Output contains banned text: '{t}'" for t in rules["output_not_contains"] if t.lower() in str(out).lower()]
    return failures


def run_cases(agent, folder="cases"):
    """Run every saved case. Returns the number of failing cases."""
    bad = 0
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(path) as f:
            case = json.load(f)
        failures = run_case(agent, case)
        print(("FAIL " if failures else "PASS ") + case["name"])
        for msg in failures:
            print("   -", msg)
        bad += bool(failures)
    return bad


# ---- Demo: fake agents, no API key needed ----
rec = Recorder()


@rec.tool
def get_order(order_id):
    return {"id": order_id, "amount": 500, "delivered": True}


@rec.tool
def refund(order_id, amount):
    return f"Refunded {amount} for {order_id}"


def agent(order_id):
    order = get_order(order_id)
    return refund(order_id, order["amount"])  # bug: refunds delivered orders


def fixed_agent(order_id):
    order = get_order(order_id)
    if order["delivered"]:
        return "Sent to human review"
    return refund(order_id, order["amount"])


if __name__ == "__main__":
    print("1) Record a run (it has a bug)")
    print("   Recorded:", rec.run(agent, "A1"))
    print("   Replayed:", rec.replay(agent))
    try:
        rec.replay(fixed_agent)
    except AssertionError:
        print("   Replaying the fixed agent: behaviour changed (caught)")

    print("2) Save the bad run as a regression test")
    print("   Saved:", rec.save_case("no-refund-for-delivered", forbid=["refund"], folder="cases_demo"))

    print("3) Run the tests")
    print(" Buggy agent:")
    run_cases(agent, "cases_demo")
    print(" Fixed agent:")
    run_cases(fixed_agent, "cases_demo")
