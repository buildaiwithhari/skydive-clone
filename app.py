"""
app.py - a small always-on-top window for Skydive.

One button does three jobs:
  idle       -> "Speak"       : start listening
  listening  -> "Stop & send" : stop recording early and send what you said
  working    -> "Stop"        : cancel the running task

All the real work (voice, agent, tools) is in main.py, this file is only the window.
Run it with:  python app.py
"""
import ctypes
import queue
import threading
import tkinter as tk
from tkinter import scrolledtext

import main   # reuses record_and_transcribe() and run_agent()

messages = queue.Queue()        # worker threads put things here, the window reads them
job_id = 0                      # each new command gets a new number; a new number cancels the old one
state = "idle"                  # "idle" | "listening" | "working"
stop_listening = threading.Event()
run_lock = threading.Lock()     # only one agent run at a time


def show(text: str):
    messages.put(("log", text))


def set_state(new_state: str):
    global state
    state = new_state
    messages.put(("state", new_state))


# ---------------------------------------------------------------- the work (runs in a thread)
def work(my_id: int):
    try:
        stop_listening.clear()
        set_state("listening")
        show("🎙 Listening...")
        said = main.record_and_transcribe(stop_listening)
        if my_id != job_id:                                  # a newer command took over
            return

        set_state("working")
        show(f"🗣 You: {said or '(nothing heard)'}")
        if not any(c.isalpha() for c in said):               # ignore silence
            return

        with run_lock:                                       # wait if an old run is still finishing
            if my_id == job_id:
                main.run_agent(
                    said,
                    show=lambda text: show(text) if my_id == job_id else None,
                    cancelled=lambda: my_id != job_id,
                )
    except Exception as error:
        if my_id == job_id:
            show(f"⚠ Error: {error}")
    finally:
        if my_id == job_id:
            set_state("idle")


def on_button():
    global job_id
    if state == "listening":
        stop_listening.set()                                 # stop recording early and send it
        return
    if state == "working":
        job_id += 1
        set_state("idle")
        show("⛔ Stopped")
        return
    job_id += 1                                              # a new number cancels whatever was running
    threading.Thread(target=work, args=(job_id,), daemon=True).start()


# ---------------------------------------------------------------- the window
root = tk.Tk()
root.title("🪂 Skydive")
root.attributes("-topmost", True)                            # always on top
width, height = 360, 340
x = root.winfo_screenwidth() - width - 30
y = root.winfo_screenheight() - height - 90                  # above the taskbar, away from the corner
root.geometry(f"{width}x{height}+{x}+{y}")
root.configure(bg="#111827")

BUTTONS = {                                                  # state -> (text, color)
    "idle": ("🎙  Speak", "#6366f1"),
    "listening": ("⏹  Stop & send", "#ef4444"),
    "working": ("⏹  Stop", "#ef4444"),
}

button = tk.Button(root, text=BUTTONS["idle"][0], bg=BUTTONS["idle"][1], fg="white",
                   font=("Segoe UI", 13, "bold"), relief="flat", command=on_button)
button.pack(fill="x", padx=10, pady=10)

log = scrolledtext.ScrolledText(root, wrap="word", font=("Consolas", 10), bg="#1f2937", fg="#e5e7eb",
                                relief="flat", state="disabled")
log.pack(fill="both", expand=True, padx=10, pady=(0, 10))


def add_line(text):
    log.config(state="normal")
    log.insert("end", text + "\n\n")
    log.see("end")
    log.config(state="disabled")


def check_messages():                                        # runs every 100ms on the window thread
    while not messages.empty():
        kind, value = messages.get()
        if kind == "log":
            add_line(value)
        else:
            text, color = BUTTONS[value]
            button.config(text=text, bg=color, activebackground=color)
    root.after(100, check_messages)


# Windows only: clicking this window will NOT steal keyboard focus from the app
# the agent is typing into. (If it fails on Mac/Linux, the window still works.)
try:
    root.update()
    hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
    style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
    ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x08000000)   # WS_EX_NOACTIVATE
except Exception:
    pass

add_line("Click Speak and say a command.\nClick again to cancel or re-record.\nMouse in a screen corner = emergency stop.")
check_messages()
root.mainloop()