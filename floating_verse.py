import json
import random
import tkinter as tk
import urllib.request
from http.client import HTTPException
from math import sqrt
from queue import Empty, SimpleQueue
from threading import Thread

VERSE_URL = "https://bible-api.com/data/web/random"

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


def get_verse():
    try:
        with urllib.request.urlopen(VERSE_URL, timeout=4) as response:
            verse = json.load(response)["random_verse"]
        book = verse["book"].strip()
        text = " ".join(verse["text"].split())
        chapter, number = int(verse["chapter"]), int(verse["verse"])
        if book and text and chapter > 0 and number > 0:
            return f'"{text}"\n— {book} {chapter}:{number}'
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        # Leave the local verse visible if the service is unreachable or malformed.
        return None


class FloatingVerse:
    DEFAULT_WIDTH = 340
    DEFAULT_HEIGHT = 130
    DEFAULT_FONT_SIZE = 10
    TEXT_MARGINS = (22, 30)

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
        self.label.pack(fill="both", expand=True, padx=self.TEXT_MARGINS)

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

        self.results = SimpleQueue()
        self.fetching = False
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
        self.width = max(200, width + (-dx if self.resize_left else dx))
        self.height = max(80, height + event.y_root - start_y)
        # Doubling both dimensions doubles the font; either axis can resize it.
        scale = sqrt((self.width / self.DEFAULT_WIDTH) * (self.height / self.DEFAULT_HEIGHT))
        font_size = max(8, min(48, round(self.DEFAULT_FONT_SIZE * scale)))
        self.label.config(font=("Sans", font_size), wraplength=self.width - sum(self.TEXT_MARGINS))
        x = window_x + width - self.width if self.resize_left else window_x
        self._fit_window(f"+{x}+{self.root.winfo_y()}")

    def _fit_window(self, position=""):
        # Keep the chosen size, growing vertically only when the verse needs it.
        height = max(self.height, self.label.winfo_reqheight())
        self.root.geometry(f"{self.width}x{height}{position}")

    def refresh_verse(self):
        self.label.config(text=offline_verse(self.label.cget("text")))
        self._fit_window()
        if self.fetching:
            return
        self.fetching = True
        Thread(target=self._fetch_verse, daemon=True).start()
        self.root.after(50, self._check_result)

    def _fetch_verse(self):
        # Only the main thread may touch Tk, even when closing during a fetch.
        verse = None
        try:
            verse = get_verse()
        finally:
            self.results.put(verse)

    def _check_result(self):
        try:
            verse = self.results.get_nowait()
        except Empty:
            self.root.after(50, self._check_result)
            return
        self.fetching = False
        if verse:
            self.label.config(text=verse)
            self._fit_window()

    def auto_refresh(self):
        self.refresh_verse()
        self.root.after(3600000, self.auto_refresh)

    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    FloatingVerse().run()
