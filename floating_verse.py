import json
import random
import re
import signal
import tkinter as tk
import urllib.request
from http.client import HTTPException
from math import sqrt
from queue import Empty, SimpleQueue
from threading import Thread
from urllib.parse import quote

API_URL = "https://bible-api.com/"

# Fallback offline verses in case there is no internet connection
OFFLINE_VERSES = [
    ("Philippians 4:13", "I can do all things through Christ who strengthens me."),
    ("Proverbs 3:5-6", "Trust in the Lord with all your heart and lean not on your own understanding."),
    ("Psalm 23:1", "The Lord is my shepherd; I shall not want."),
    ("Joshua 1:9", "Be strong and courageous. Do not be afraid; do not be discouraged, for the Lord your God will be with you wherever you go."),
    ("Romans 8:28", "And we know that in all things God works for the good of those who love him.")
]


def offline_verse(current=""):
    choices = [f'"{text}"\n— {ref}' for ref, text in OFFLINE_VERSES]
    return random.choice([verse for verse in choices if verse != current] or choices)


def get_verse(reference=""):
    path = quote(reference, safe=":") if reference else "data/web/random"
    try:
        with urllib.request.urlopen(API_URL + path, timeout=4) as response:
            data = json.load(response)
        if reference:
            verse = data
            ref = verse["reference"].strip()
        else:
            verse = data["random_verse"]
            book = verse["book"].strip()
            chapter, number = int(verse["chapter"]), int(verse["verse"])
            if not book or chapter < 1 or number < 1:
                return None
            ref = f"{book} {chapter}:{number}"
        text = " ".join(verse["text"].split())
        if ref and text:
            return f'"{text}"\n— {ref}'
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None


class FloatingVerse:
    DEFAULT_WIDTH = 560
    DEFAULT_HEIGHT = 220
    DEFAULT_FONT_SIZE = 18
    TEXT_MARGINS = (22, 30)
    PICKER_FONT = ("Sans", 13)
    PICKER_GAP = 12

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Floating Bible Verse")

        # Keep window always on top and remove title bar borders
        self.root.attributes("-topmost", True)
        self.root.overrideredirect(True)
        self.root.attributes("-alpha", 0.88)  # Slight transparency
        self.root.configure(bg="#1e1e2e")

        # Position in top-right corner
        screen_w = self.root.winfo_screenwidth()
        self.width = self.DEFAULT_WIDTH
        self.height = self.DEFAULT_HEIGHT
        self.root.geometry(f"+{screen_w - self.width - 20}+40")

        # Verse label
        self.label = tk.Label(
            self.root,
            text="",
            fg="#cdd6f4",
            bg="#1e1e2e",
            font=("Sans", self.DEFAULT_FONT_SIZE),
            wraplength=self.width - sum(self.TEXT_MARGINS),
            justify="left",
            borderwidth=0,
            padx=0,
            pady=10
        )
        self.choose_button = tk.Button(
            self.root, text="Choose verse", command=self.open_picker, cursor="hand2",
            font=("Sans", 11), relief="flat", borderwidth=0, highlightthickness=0,
            bg="#1e1e2e", fg="#89b4fa", activebackground="#313244", activeforeground="#cdd6f4",
        )
        self.footer_height = self.choose_button.winfo_reqheight() + 6
        self.choose_button.place(relx=0.5, rely=1, anchor="s", y=-3)
        self.label.pack(fill="both", expand=True, padx=self.TEXT_MARGINS,
                        pady=(0, self.footer_height))

        self.close_button = tk.Button(
            self.root, text="×", command=self.root.destroy, cursor="hand2",
            font=("Sans", 14), relief="flat", borderwidth=0, highlightthickness=0,
            fg="#cdd6f4", bg="#1e1e2e", activeforeground="#1e1e2e", activebackground="#f38ba8",
        )
        self.close_button.place(relx=1, x=-3, y=3, anchor="ne", width=24, height=24)

        # The left grip lets the window grow even against the right screen edge.
        for left in (True, False):
            grip = tk.Canvas(
                self.root, bg="#1e1e2e", highlightthickness=0,
                cursor="bottom_left_corner" if left else "bottom_right_corner",
            )
            grip.place(relx=0 if left else 1, rely=1, anchor="sw" if left else "se",
                       width=22, height=22)
            for length in (4, 8, 12):
                x = 5 if left else 17
                grip.create_line(x, 17 - length, x + (length if left else -length), 17,
                                 fill="#9399b2", width=2)
            grip.bind("<ButtonPress-1>", lambda event, side=left: self.start_resize(event, side))
            grip.bind("<B1-Motion>", self.do_resize)

        self.picker = None
        self.root.bind("<Configure>", self._position_picker)
        self.pinned = False
        self.pending = None
        self.refresh_verse()

        # Mouse interactions: Left-drag to move, Right-click for new verse, Double-click to close
        self.label.bind("<ButtonPress-1>", self.start_move)
        self.label.bind("<B1-Motion>", self.do_move)
        self.label.bind("<Button-3>", lambda e: self.refresh_verse())
        self.label.bind("<Double-Button-1>", lambda e: self.root.destroy())

        # Auto-refresh every 60 minutes (3600000 ms)
        self.root.after(3600000, self.auto_refresh)

    def start_move(self, event):
        self.x = event.x
        self.y = event.y

    def do_move(self, event):
        x = self.root.winfo_x() + (event.x - self.x)
        y = self.root.winfo_y() + (event.y - self.y)
        self.root.geometry(f"+{x}+{y}")

    def start_resize(self, event, left):
        self.resize_left = left
        # Extra height for a long verse shouldn't increase the font on the next drag.
        self.resize_origin = (event.x_root, event.y_root, self.root.winfo_x(),
                              self.width, self.height)

    def do_resize(self, event):
        start_x, start_y, window_x, width, height = self.resize_origin
        dx = event.x_root - start_x
        min_width = max(200, self.choose_button.winfo_reqwidth() + 44)
        self.width = max(min_width, width + (-dx if self.resize_left else dx))
        self.height = max(80, height + event.y_root - start_y)
        # Doubling both dimensions doubles the font; either axis can resize it.
        scale = sqrt((self.width / self.DEFAULT_WIDTH) * (self.height / self.DEFAULT_HEIGHT))
        font_size = max(8, min(48, round(self.DEFAULT_FONT_SIZE * scale)))
        self.label.config(font=("Sans", font_size), wraplength=self.width - sum(self.TEXT_MARGINS))
        x = window_x + width - self.width if self.resize_left else window_x
        self._fit_window(f"+{x}+{self.root.winfo_y()}")

    def _fit_window(self, position=""):
        # Keep the chosen size, growing vertically only when the verse needs it.
        height = max(self.height, self.label.winfo_reqheight() + self.footer_height)
        self.root.geometry(f"{self.width}x{height}{position}")

    def _position_picker(self, event=None):
        dialog = self.picker
        if dialog is None or (event is not None and event.widget is not self.root):
            return
        gap = self.PICKER_GAP
        width, height = dialog.winfo_reqwidth(), dialog.winfo_reqheight()
        screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        left, top = self.root.winfo_rootx(), self.root.winfo_rooty()
        right = left + self.root.winfo_width()
        x = right - width
        y = top + self.root.winfo_height() + gap
        if y + height > screen_h:
            if top >= height + gap:
                y = top - height - gap
            else:
                # When neither vertical side fits, keep the controls beside the verse.
                x = left - width - gap if left >= width + gap else right + gap
                y = top
        x = max(0, min(x, screen_w - width))
        y = max(0, min(y, screen_h - height))
        dialog.geometry(f"+{x}+{y}")

    def open_picker(self):
        if self.picker is not None:
            self._position_picker()
            self.picker.lift()
            self.entry.focus_force()
            return

        dialog = self.picker = tk.Toplevel(self.root)
        dialog.withdraw()
        dialog.title("Choose a verse")
        # Match the borderless widget so the window manager won't recenter the picker.
        dialog.overrideredirect(True)
        dialog.attributes("-topmost", True)
        dialog.configure(bg="#1e1e2e", padx=22, pady=18, highlightthickness=1,
                         highlightbackground="#585b70", highlightcolor="#89b4fa")
        dialog.protocol("WM_DELETE_WINDOW", self.close_picker)
        dialog.bind("<Escape>", lambda event: self.close_picker())

        def button(text, command):
            return tk.Button(dialog, text=text, command=command, cursor="hand2", font=self.PICKER_FONT,
                             bg="#313244", fg="#cdd6f4", activebackground="#45475a",
                             activeforeground="white", relief="flat", padx=14, pady=7)

        def heading(text, row):
            tk.Label(dialog, text=text, font=self.PICKER_FONT, bg="#1e1e2e", fg="#cdd6f4", anchor="w").grid(
                row=row, columnspan=2, sticky="ew", pady=(0, 5))

        tk.Label(dialog, text="Choose a verse", font=("Sans", 15, "bold"),
                 bg="#1e1e2e", fg="#cdd6f4").grid(row=0, column=0, sticky="w")
        button("×", self.close_picker).grid(row=0, column=1, sticky="e")
        dialog.grid_rowconfigure(0, pad=10)
        heading("Enter a reference, e.g. John 3:16 or Psalm 23:1-3", 1)
        self.entry = tk.Entry(dialog, bg="#313244", fg="white", insertbackground="white",
                              readonlybackground="#313244", relief="flat", font=("Sans", 14))
        self.entry.grid(row=2, column=0, sticky="nsew", padx=(0, 8), ipady=5)
        self.entry.bind("<Return>", lambda event: self.lookup())
        self.show_button = button("Show", self.lookup)
        self.show_button.configure(bg="#89b4fa", fg="#1e1e2e")
        self.show_button.grid(row=2, column=1, sticky="ew")
        self.status = tk.Label(dialog, font=("Sans", 11), bg="#1e1e2e", fg="#fab387", anchor="w")
        self.status.grid(row=3, columnspan=2, sticky="ew", pady=5)

        heading("Available offline", 4)
        for row, (ref, text) in enumerate(OFFLINE_VERSES, start=5):
            verse = f'"{text}"\n— {ref}'
            button(ref, lambda value=verse: self.select_verse(value)).grid(
                row=row, columnspan=2, sticky="ew", pady=2)
        button("Random verse", self.refresh_verse).grid(column=0, sticky="w", pady=(12, 0))
        button("Cancel", self.close_picker).grid(row=5 + len(OFFLINE_VERSES), column=1,
                                                sticky="e", pady=(12, 0))
        dialog.columnconfigure(0, weight=1, minsize=400)
        dialog.update_idletasks()
        self._position_picker()
        dialog.deiconify()
        dialog.lift()
        self.entry.focus_force()

    def close_picker(self):
        if self.picker is not None:
            self.pending = None
            self.picker.destroy()
            self.picker = None

    def lookup(self):
        if self.show_button["state"] == "disabled":
            return
        reference = " ".join(self.entry.get().split()).replace("–", "-")
        if not re.fullmatch(r"[1-3]?\s*[A-Za-z. ]+\s+\d+:\d+(?:-\d+)?", reference):
            self.status.config(text="Use a reference like John 3:16 or John 3:16-17.")
            return
        self.status.config(text="Looking up verse…")
        self.show_button.config(state="disabled")
        self.entry.config(state="readonly")
        self._request_verse(reference)

    def select_verse(self, verse):
        self.close_picker()
        self.pinned = True
        self.label.config(text=verse)
        self._fit_window()

    def refresh_verse(self):
        self.close_picker()
        self.pinned = False
        self.label.config(text=offline_verse(self.label.cget("text")))
        self._fit_window()
        if self.pending is None:
            self._request_verse()

    def _request_verse(self, reference=""):
        # A new lookup supersedes older requests, even if they finish later.
        results = self.pending = SimpleQueue()
        Thread(target=self._fetch_verse, args=(results, reference), daemon=True).start()
        self.root.after(50, self._check_result, results, reference)

    @staticmethod
    def _fetch_verse(results, reference):
        # Only the main thread may touch Tk, even when closing during a fetch.
        verse = None
        try:
            verse = get_verse(reference)
        finally:
            results.put(verse)

    def _check_result(self, results, reference):
        if results is not self.pending:
            return
        try:
            verse = results.get_nowait()
        except Empty:
            self.root.after(50, self._check_result, results, reference)
            return
        self.pending = None
        if reference:
            if verse:
                self.select_verse(verse)
                return
            self.status.config(text="Check the reference or your internet connection.")
            self.show_button.config(state="normal")
            self.entry.config(state="normal")
            self.entry.focus_set()
        elif verse:
            self.label.config(text=verse)
            self._fit_window()

    def auto_refresh(self):
        if not self.pinned and self.picker is None:
            self.refresh_verse()
        self.root.after(3600000, self.auto_refresh)

    def run(self):
        stopping = False

        def request_stop(signum, frame):
            nonlocal stopping
            stopping = True

        def check_stop():
            # Keep Tk responsive to terminal signals even when the widget is idle.
            if stopping:
                self.root.destroy()
            else:
                self.root.after(100, check_stop)

        signals = [signal.SIGINT, signal.SIGTERM]
        if hasattr(signal, "SIGHUP"):
            signals.append(signal.SIGHUP)
        previous = {sig: signal.signal(sig, request_stop) for sig in signals}
        try:
            check_stop()
            self.root.mainloop()
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)

if __name__ == "__main__":
    FloatingVerse().run()
