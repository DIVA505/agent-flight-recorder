<img width="1832" height="807" alt="Screenshot 2026-12-13 173910" src="https://github.com/user-attachments/assets/cc4a2d5b-d3a9-4638-b662-2e8e137a2c46" />
<img width="1840" height="748" alt="Screenshot 2026-12-13 174739" src="https://github.com/user-attachments/assets/d5940c1e-bd00-444b-b3b3-2b728283e25d" />

# Agent Flight Recorder

Records every tool call and model reply of an AI agent, replays runs exactly, and turns bad runs into regression tests.

## Files
- `flight_recorder.py` - recorder, replay engine and test runner (offline demo included)
- `gemini_agent.py` - example agent using the free Gemini API
- `regression.py` - command line to save and run regression tests

## Run
    pip install -r requirements.txt
    python flight_recorder.py                 # offline demo, no key needed

    # with Gemini (key from https://aistudio.google.com/api-keys)
    $env:GEMINI_API_KEY="your-key"            # PowerShell; Mac/Linux: export GEMINI_API_KEY="your-key"
    python gemini_agent.py                    # records a run, then replays it with zero API calls
    python regression.py save no-refund --forbid refund
    python regression.py run                  # runs every saved test against the live model

## How tests work
A test stores the input plus the saved tool results. When you run it, the model runs live but tools answer
from the saved results, so nothing real happens. Rules (--forbid, --require, --contains, --not-contains)
define what correct behaviour is.

## Roadmap
1. Web timeline viewer
2. "What if" replay (edit one tool result)
3. Auto-suggest rules from a failed run
