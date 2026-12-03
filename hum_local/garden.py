"""Draw the four timed brushing beds with local Tk shapes."""

from math import cos, pi, sin
import tkinter as tk

from .motor import QUADRANTS, QUADRANT_SECONDS, TARGET_SECONDS


# Row, column, background, petal color, center color, and petal count.
BEDS = {
    "Upper right": (0, 1, "#fff4d9", "#de940e", "#683d10", 9),
    "Upper left": (0, 0, "#fbe9ef", "#ca527a", "#fff3b4", 5),
    "Lower left": (1, 0, "#ece8ff", "#7f5ac6", "#fff1ad", 6),
    "Lower right": (1, 1, "#e5f3fc", "#3488b5", "#fff5be", 7),
}
GREEN = "#21634e"


class GardenScene:
    def __init__(self, parent, family):
        self.canvas = tk.Canvas(parent, bg="#f3faf7", highlightthickness=0, bd=0,
                                width=540, height=300)
        self.canvas.pack(expand=True, fill="both", padx=24, pady=4)
        self.family = family
        self.progress = (0.0,) * len(QUADRANTS)
        self.active = None
        self._painted = None
        self.canvas.bind("<Configure>", self._draw)

    def show(self, elapsed, running):
        self.progress = tuple(
            min(1.0, max(0.0, elapsed / QUADRANT_SECONDS - index))
            for index in range(len(QUADRANTS))
        )
        self.active = (int(elapsed // QUADRANT_SECONDS)
                       if running and 0 <= elapsed < TARGET_SECONDS else None)
        self._draw()

    def _draw(self, event=None):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width < 80 or height < 80:
            return
        # Redraw only for a visible increment of growth or a change of layout.
        state = (width, height, self.active, tuple(int(100 * part) for part in self.progress))
        if state == self._painted:
            return
        self._painted = state
        self.canvas.delete("all")
        gap = 12
        bed_width, bed_height = (width - gap) / 2, (height - gap) / 2
        for index, area in enumerate(QUADRANTS):
            row, col, sky, petal, center, petals = BEDS[area]
            left, top = col * (bed_width + gap), row * (bed_height + gap)
            self._bed(left, top, bed_width, bed_height, area, sky, petal, center, petals,
                      self.progress[index], self.active == index)

    def _bed(self, x, y, width, height, area, sky, petal, center, petals, growth, active):
        canvas = self.canvas
        canvas.create_rectangle(x + 2, y + 2, x + width - 2, y + height - 2,
                                fill=sky, outline=GREEN if active else "#c5d8ce",
                                width=3 if active else 1)
        canvas.create_text(x + 15, y + 16, text=area, anchor="w",
                           fill="#17392e", font=(self.family, 11, "bold"))
        midpoint, ground = x + width / 2, y + height - 23
        canvas.create_oval(midpoint - width * .29, ground - 9, midpoint + width * .29, ground + 6,
                           fill="#d7e5c3", outline="")
        canvas.create_oval(midpoint - width * .15, ground - 5, midpoint + width * .15, ground + 4,
                           fill="#a3bb83", outline="")
        canvas.create_oval(midpoint - 4, ground - 5, midpoint + 4, ground + 1,
                           fill="#8d5b3e", outline="")
        if growth > 0:
            self._plant(midpoint, ground, min(width * .43, max(1, height - 60)), growth,
                        petal, center, petals)
        meter_start, meter_end = x + 15, x + width - 15
        meter_y = y + height - 10
        canvas.create_line(meter_start, meter_y, meter_end, meter_y,
                           fill="#bdd0c2", width=4, capstyle="round")
        if growth > 0:
            canvas.create_line(meter_start, meter_y, meter_start + (meter_end - meter_start) * growth,
                               meter_y, fill=GREEN, width=4, capstyle="round")

    def _plant(self, x, ground, size, growth, petal, center, petals):
        canvas = self.canvas
        stem = size * min(1, growth / .66) * .70
        top = ground - stem
        canvas.create_line(x, ground, x - stem * .08, ground - stem * .45, x, top,
                           smooth=True, fill=GREEN, width=3, capstyle="round")
        for direction, position in ((-1, .30), (1, .56)):
            leaf = stem * .38
            y = ground - stem * position
            canvas.create_polygon(x, y, x + leaf * direction * .48, y - leaf * .94,
                                  x + leaf * direction, y - leaf * .76,
                                  x + leaf * direction * .58, y - leaf * .16,
                                  fill="#418757" if direction < 0 else "#62a76b", smooth=True)

        bloom = size * max(0, growth - .36) / .64 * .23
        if bloom < 2:
            return
        for i in range(petals):
            angle = (-.25 + i / petals) * 2 * pi
            px, py = x + cos(angle) * bloom * .75, top + sin(angle) * bloom * .75
            r = bloom * .58
            canvas.create_oval(px - r, py - r, px + r, py + r, fill=petal, outline="")
        r = bloom * .48
        canvas.create_oval(x - r, top - r, x + r, top + r, fill=center, outline="")
        if growth >= 1:
            for dx, dy, r in ((-1.8, -.3, 2.4), (1.7, -.7, 2), (1.45, .32, 1.5)):
                px, py = x + dx * bloom, top + dy * bloom
                canvas.create_oval(px - r, py - r, px + r, py + r, fill=petal, outline="")
