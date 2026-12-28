"""
main.py - Skydive brain: voice -> text -> LangChain agent -> tools.
(No terminal loop here. Run `python app.py` to use it.)

  You speak -> Whisper turns speech into text (Groq)
            -> LangChain agent decides which tools to use (Groq LLM)
            -> tools control your computer (pyautogui) and look at it (Groq vision)
"""
import io
import os
import threading
import time
import wave

import sounddevice as sd
from dotenv import load_dotenv
from groq import Groq
from langchain.agents import create_agent
from langchain_groq import ChatGroq
from langgraph.checkpoint.memory import InMemorySaver

from tools import ALL_TOOLS, ask_about_screen

load_dotenv()

RECORD_SECONDS = 8          # maximum recording time
SAMPLE_RATE = 16000

# ---------------------------------------------------------------- STEP 1: Hear (speech -> text)
# LangChain has no Groq speech-to-text wrapper, so this one uses Groq's own library.
groq_client = Groq()


def record_and_transcribe(stop_early: threading.Event | None = None) -> str:
    """Record from the mic until the time limit (or until stop_early is set), return the text."""
    audio = sd.rec(int(RECORD_SECONDS * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="int16")
    start = time.time()
    while time.time() - start < RECORD_SECONDS and not (stop_early and stop_early.is_set()):
        time.sleep(0.05)
    sd.stop()

    # under 0.3 seconds: nothing to transcribe
    frames = min(int((time.time() - start) * SAMPLE_RATE), len(audio))
    if frames < SAMPLE_RATE * 0.3:              
        return ""
    
    # save the recording as an in-memory .wav
    wav_file = io.BytesIO()                    
    with wave.open(wav_file, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(audio[:frames].tobytes())

    text = groq_client.audio.transcriptions.create(
        file=("speech.wav", wav_file.getvalue()),
        model=os.getenv("STT_MODEL", "whisper-large-v3-turbo"),
        response_format="text",
        # a hint so Whisper spells computer words correctly ("launch", not "learn")
        prompt="Computer voice commands: open, launch, search, type, click, Chrome, YouTube, Notepad.",
    )
    return str(text).strip()


# ---------------------------------------------------------------- STEP 2: Think (LangChain agent)
llm = ChatGroq(model=os.getenv("TEXT_MODEL", "openai/gpt-oss-120b"), temperature=0)

agent = create_agent(
    model=llm,
    tools=ALL_TOOLS,
    system_prompt=(
        "You are Skydive, a voice assistant that controls the user's computer with tools. "
        "The user's words come from speech-to-text, so expect small typos.\n"
        "- Every command starts with a CURRENT SCREEN description. If the command does not name an app "
        "or website, continue in what is already on screen (the active window): do NOT open_app or "
        "switch windows unless the screen shows the task cannot be done there.\n"
        "- Use look_at_screen for more detail or to check your work.\n"
        "- Prefer keyboard shortcuts and open_app over clicking.\n"
        "- Use run_python for math, files and anything custom (always print results).\n"
        "- Check your work with look_at_screen after important steps.\n"
        "- A small always-on-top 'Skydive' window sits in a screen corner. Ignore it.\n"
        "- Finish with one short, friendly sentence.\n"
        "IMPORTANT: you DO the task yourself with tools. Never explain how a human could do it and "
        "never write tutorials. If the request is unclear, ask one short question.\n"
        "To open a website: open_app chrome, then hotkey 'ctrl,l', type_text the address, press_key 'enter'. "
        "To search YouTube, go straight to youtube.com/results?search_query=your+words"
    ),
    checkpointer=InMemorySaver(),   # gives the agent memory between your commands
)

thread_id = "skydive-0"             # the agent's conversation id


# ---------------------------------------------------------------- STEP 3: Act
def run_agent(user_text: str, show=print, cancelled=lambda: False):
    """Run the agent.
    show(text)   -> any function that displays a line (the window passes its own)
    cancelled()  -> return True to stop the agent after its current step"""
    global thread_id
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 30}
    waiting_for_tool = False

    # First look at the screen, so the agent knows where it is and can continue from there
    show("👀 Checking the screen...")
    try:
        screen = ask_about_screen(
            "Briefly describe this screen: which app or window is in front (active) and what is "
            "visible in it (page, text boxes, buttons, text). Ignore the small 'Skydive' window in the corner."
        )
    except Exception as error:
        screen = f"(could not read the screen: {error})"
    show(f"   screen: {screen[:200]}")
    if cancelled():
        return

    inputs = {"messages": [{"role": "user", "content": f"CURRENT SCREEN: {screen}\n\nCOMMAND: {user_text}"}]}

    for step in agent.stream(inputs, config, stream_mode="updates"):
        for update in step.values():
            for msg in (update or {}).get("messages", []):
                for call in getattr(msg, "tool_calls", []):          
                    waiting_for_tool = True
                    show(f"🔧 {call['name']}  {call['args']}")
                if msg.type == "tool":                            
                    waiting_for_tool = False
                    show(f"   -> {str(msg.content)[:150]}")
                if msg.type == "ai" and msg.content and not msg.tool_calls:
                    show(f"🪂 Skydive: {msg.content}")
        # chat history is half-finished, so start a fresh conversation
        if cancelled():
            if waiting_for_tool:     
                thread_id = f"skydive-{time.time_ns()}"
            return