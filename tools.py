"""
tools.py - everything the AI agent is allowed to DO.

A "tool" is just a normal Python function with the @tool decorator.
The docstring is important: the AI reads it to decide WHEN to use the tool.
"""
import base64
import io
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time

import pyautogui
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from langchain_groq import ChatGroq

load_dotenv()

pyautogui.FAILSAFE = True   # emergency stop: move the mouse into a screen corner
pyautogui.PAUSE = 0.5       # small pause after every pyautogui action

ASK_BEFORE_RUNNING_CODE = False   # set True to approve AI-written code before it runs

# The VISION model (a LangChain chat model, same class as the text model)
vision_llm = ChatGroq(
    model=os.getenv("VISION_MODEL", "qwen/qwen3.6-27b"),
    temperature=0,
)


def ask_about_screen(question: str) -> str:
    """Take a screenshot and send it + a question to the vision model."""
    shot = pyautogui.screenshot().convert("RGB")
    shot.thumbnail((1280, 1280))                      # shrink to keep the upload small
    buffer = io.BytesIO()
    shot.save(buffer, format="JPEG", quality=80)
    image_b64 = base64.b64encode(buffer.getvalue()).decode()

    message = HumanMessage(content=[
        {"type": "text", "text": question},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
    ])
    answer = vision_llm.invoke([message]).content
    # Qwen may add its "thinking" in <think> tags: remove it, we only want the answer
    return re.sub(r"<think>.*?</think>", "", answer, flags=re.S).strip()


# ------------------------------------------------------------------ TOOL 1: Python
@tool
def run_python(code: str) -> str:
    """Write and run Python code on the user's computer. Use it for math, files,
    data processing, web requests, or anything the other tools can't do.
    Always print() the results you want to see."""
    if ASK_BEFORE_RUNNING_CODE:
        print("\nAI wants to run:\n" + code)
        if input("Run it? (y/n) ").lower() != "y":
            return "User said no."

    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
        path = f.name
    try:
        result = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=60)
        return (result.stdout + result.stderr).strip()[:3000] or "(no output)"
    except subprocess.TimeoutExpired:
        return "Code took longer than 60 seconds and was stopped."
    finally:
        os.remove(path)


# ------------------------------------------------------------------ TOOL 2-3: Vision
@tool
def look_at_screen(question: str) -> str:
    """Take a screenshot and answer a question about it,
    e.g. 'What apps are open?' or 'Is there an error message?'"""
    return ask_about_screen(question)


@tool
def click_on_element(description: str) -> str:
    """Find something on the screen (e.g. 'the Save button') using vision, then click it."""
    answer = ask_about_screen(
        f"Find this on the screen: {description}. "
        'Reply ONLY with JSON like {"x": 0.52, "y": 0.31} where x and y are the CENTER of the '
        "element as fractions between 0 and 1 (0,0 = top-left, 1,1 = bottom-right). "
        'If it is not visible reply {"x": null, "y": null}.'
    )
    match = re.search(r"\{.*?\}", answer, re.S)
    try:
        data = json.loads(match.group(0))
        fx, fy = float(data["x"]), float(data["y"])
    except Exception:
        return f"Could not find '{description}' on screen."

    width, height = pyautogui.size()
    pyautogui.click(int(fx * width), int(fy * height), duration=0.4)
    return f"Clicked '{description}'."


# ------------------------------------------------------------------ TOOL 4-6: Keyboard
@tool
def type_text(text: str) -> str:
    """Type text using the keyboard into whatever window is active."""
    pyautogui.write(text, interval=0.03)
    return "Typed the text."


@tool
def press_key(key: str) -> str:
    """Press one key, like 'enter', 'tab', 'esc' or 'backspace'."""
    pyautogui.press(key.lower())
    return f"Pressed {key}."


@tool
def hotkey(keys: str) -> str:
    """Press a shortcut. Separate keys with commas, e.g. 'ctrl,s' or 'alt,tab'."""
    pyautogui.hotkey(*[k.strip().lower() for k in keys.split(",")])
    return f"Pressed {keys}."


# ------------------------------------------------------------------ TOOL 7: Open apps
@tool
def open_app(name: str) -> str:
    """Open an application by name, e.g. 'notepad', 'calculator', 'chrome'."""
    system = platform.system()

    if system == "Windows":
        names = {"calculator": "calc", "google chrome": "chrome", "paint": "mspaint",
                 "file explorer": "explorer", "command prompt": "cmd"}
        try:
            os.startfile(names.get(name.lower(), name))     # same as typing it in the Run box (Win+R)
        except OSError:                                     # not found: try Start menu search instead
            pyautogui.press("win")
            time.sleep(1)
            pyautogui.write(name, interval=0.05)
            time.sleep(1)
            pyautogui.press("enter")
    elif system == "Darwin":                                # macOS
        result = subprocess.run(["open", "-a", name], capture_output=True, text=True)
        if result.returncode != 0:
            return f"Could not open {name}: {result.stderr.strip()}"
    else:                                                   # Linux
        subprocess.Popen([name.lower()])

    time.sleep(3)                                           # give the app time to appear
    return f"Launched {name}. Use look_at_screen to confirm the window is visible before continuing."


ALL_TOOLS = [run_python, look_at_screen, click_on_element, type_text, press_key, hotkey, open_app]