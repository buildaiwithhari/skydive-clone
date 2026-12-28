# 🪂 Skydive: voice-controlled computer agent

Speak a command, and an AI agent controls your computer.

```
mic -> Groq Whisper -> LangChain agent (Groq Llama) -> tools -> pyautogui / Groq vision
```

## Files
| File | What it does |
|---|---|
| `main.py` | Records your voice, transcribes it, runs the agent |
| `tools.py` | The 7 tools the agent can use |
| `.env` | Your Groq API key |

## Tools
- `run_python`: the AI writes and runs its own Python code
- `look_at_screen`, `click_on_element`: vision (screenshot -> Groq vision model)
- `type_text`, `press_key`, `hotkey`, `open_app`: keyboard / apps (pyautogui)

## Run it
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then paste your GROQ_API_KEY (get one at console.groq.com)
python main.py
```
Press Enter, speak for 6 seconds, watch the agent work.

## Try saying
- "What's on my screen right now?"
- "Open Notepad and type a poem about skydiving"
- "Calculate 15 factorial and type the answer in Notepad"

## Safety
- Move the mouse into any screen corner to stop pyautogui.
- `run_python` runs AI-written code. Set `ASK_BEFORE_RUNNING_CODE = True` in `tools.py` to approve each run.

## Mac / Linux notes
- Mac: allow Terminal for Microphone, Screen Recording and Accessibility.
- Linux: needs X11 (not Wayland).
