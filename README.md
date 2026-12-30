# Floating Verse

[Floating Verse](./floating_verse.py) is a Python desktop widget that keeps a
random Bible verse and its reference visible while you work. It opens near the
top-right corner of your screen in a small, semi-transparent window that stays
on top of other windows.

The verse refreshes every hour. At startup and on each refresh, the widget
immediately shows one of five built-in verses while it fetches a random verse
from the World English Bible via [Bible API](https://bible-api.com/). If you're
offline or the request fails, the built-in verse stays on screen.

## Run the widget

With Python 3 and Tkinter installed, run this command from the project directory:

```bash
python3 floating_verse.py
```

## Controls

- **Move:** Drag the verse text with the left mouse button.
- **Resize:** Drag either bottom corner. The text scales with the window.
- **Refresh:** Right-click the verse to get another one.
- **Close:** Click **×** or double-click the verse.
