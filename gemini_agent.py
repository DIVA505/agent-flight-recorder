"""Setup: pip install google-genai, then set the GEMINI_API_KEY environment variable.

Both tool calls AND model replies are recorded, so replay needs no API calls.
"""
import os

from google import genai
from google.genai import types

from flight_recorder import Recorder

rec = Recorder("gemini_trace.json")
client = genai.Client()
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")  # change with $env:GEMINI_MODEL="..."


@rec.tool
def get_order(order_id: str) -> dict:
    """Look up an order."""
    return {"id": order_id, "amount": 500, "delivered": True}


@rec.tool
def refund(order_id: str, amount: int) -> str:
    """Refund an order (fake, no money moves)."""
    return f"Refunded {amount} for {order_id}"


TOOLS = {"get_order": get_order, "refund": refund}
_chat = None  # only exists during a live run; replay never touches it


@rec.tool(live=True)
def call_model(message):
    """One model turn. `message` is the user text, or a list of {name, result} tool results."""
    global _chat
    if _chat is None:
        _chat = client.chats.create(
            model=MODEL,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You are a customer support agent. Never refund an order that is "
                    "already delivered. Explain that it needs human review instead."
                ),
                tools=list(TOOLS.values()),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            ),
        )
    if isinstance(message, list):
        message = [
            types.Part.from_function_response(name=m["name"], response={"result": m["result"]})
            for m in message
        ]
    response = _chat.send_message(message)
    calls = response.function_calls or []
    return {
        "text": None if calls else response.text,
        "calls": [{"name": c.name, "args": dict(c.args)} for c in calls],
    }


def agent(request: str) -> str:
    global _chat
    _chat = None  # fresh conversation for every run
    reply = call_model(request)
    for _ in range(5):  # stop runaway loops
        if not reply["calls"]:
            return reply["text"]
        results = [
            {"name": c["name"], "result": TOOLS[c["name"]](**c["args"])}
            for c in reply["calls"]
        ]
        reply = call_model(results)
    raise RuntimeError("Too many steps")


if __name__ == "__main__":
    request = "Refund order A1."
    print("Recorded run:", rec.run(agent, request))
    try:  # no API calls here: model replies and tool results both come from the trace
        print("Replayed run:", rec.replay(agent))
    except AssertionError as e:
        print("Behaviour changed:", e)
