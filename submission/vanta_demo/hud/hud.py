"""B4 HUD: a small always-on-top window with transcript, route, per-stage latency and tokens.

It is non-activating (WS_EX_NOACTIVATE), so it never steals focus from the window you dictate into.
Other threads post dicts to `events`; the HUD polls the queue on the Tk thread.
"""
from __future__ import annotations

import ctypes
import queue
import tkinter as tk

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008

BG, FG, MUT, OK, BAD, ACC = "#16161a", "#ecebe6", "#9b9a94", "#7fd49a", "#f0a493", "#8fa8ff"


class Hud:
    def __init__(self, events: "queue.Queue[dict]"):
        self.events = events
        self.root = tk.Tk()
        r = self.root
        r.title("VANTA HUD")
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.attributes("-alpha", 0.92)
        r.configure(bg=BG)
        w, h = 520, 196
        r.geometry(f"{w}x{h}+{r.winfo_screenwidth() - w - 24}+{24}")
        f = ("Segoe UI", 11)
        self.state = tk.Label(r, text="starting…", font=("Segoe UI Semibold", 12), fg=ACC, bg=BG, anchor="w")
        self.said = tk.Label(r, text="", font=("Segoe UI", 13), fg=FG, bg=BG, anchor="w", wraplength=w - 24, justify="left")
        self.route = tk.Label(r, text="", font=f, fg=MUT, bg=BG, anchor="w")
        self.timing = tk.Label(r, text="", font=("Consolas", 10), fg=FG, bg=BG, anchor="w", justify="left")
        self.reply = tk.Label(r, text="", font=f, fg=OK, bg=BG, anchor="w", wraplength=w - 24, justify="left")
        self.sys = tk.Label(r, text="", font=("Consolas", 9), fg=MUT, bg=BG, anchor="w")
        for lab in (self.state, self.said, self.route, self.timing, self.reply, self.sys):
            lab.pack(fill="x", padx=12, pady=1)
        r.update_idletasks()
        self._no_activate()
        r.after(50, self._poll)

    def _no_activate(self):
        hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)

    def _poll(self):
        try:
            while True:
                e = self.events.get_nowait()
                if e.get("quit"):
                    self.root.destroy()
                    return
                if "state" in e:
                    self.state.config(text=e["state"], fg=e.get("color", ACC))
                if "transcript" in e:
                    self.said.config(text=f"“{e['transcript']}”" if e["transcript"] else "")
                if "route" in e:
                    self.route.config(text=e["route"])
                if "timing" in e:
                    self.timing.config(text=e["timing"])
                if "reply" in e:
                    self.reply.config(text=e["reply"], fg=OK if e.get("ok", True) else BAD)
                if "sys" in e:
                    self.sys.config(text=e["sys"])
        except queue.Empty:
            pass
        self.root.after(50, self._poll)

    def run(self):
        self.root.mainloop()
