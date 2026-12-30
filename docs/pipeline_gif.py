"""Rysuje docs/pipeline.gif, czyli animację pipeline'u na górę README.

Bolid zjeżdża po półkach z prezentami. Każda półka to etap, a w prezentach są metody:
nazwa wyskakuje z pudełka, a w środku zostaje animowana ikona z tabeli ICONS.
Nazwy metod są czytane z dekoratorów @registry w src/f1_analysis/steps/, więc po dodaniu
nowej wystarczy uruchomić ponownie: python docs/pipeline_gif.py (wymaga tylko Pillow).
"""
import ast
import math
import random
import struct
from pathlib import Path

from PIL import GifImagePlugin, Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
STEPS = ROOT / "src" / "f1_analysis" / "steps"
OUTPUT = ROOT / "docs" / "pipeline.gif"

FRAME_MS = 60
DRIVE, DROP = 27, 7  # klatki przejazdu po półce i skoku na następną
FINAL, CLOSING = 104, 22  # pit stop z wynikiem, w tym zamykanie prezentów przed pętlą
PX = 4  # rozmiar "piksela" bolidu i mechaników

BACKGROUND, PANEL, BORDER, ROAD = "#0d1117", "#161b22", "#30363d", "#21262d"
TEXT, MUTED, SNOW, BLACK = "#e6edf3", "#8b949e", "#f0f6fc", "#05070a"
RED, GREEN, YELLOW, BLUE = "#ff5a4f", "#3fb950", "#f2cc60", "#58a6ff"
LIGHTS = (RED, YELLOW, GREEN, BLUE)

WIDTH, HEIGHT = 960, 780
GUTTER, LABEL_WIDTH = 78, 104
FIRST_TOP, PITCH, BOX_H = 104, 86, 38
NAME_FRAMES = 24  # jak długo widać nazwę, zanim zastąpi ją ikona
LANE_Y = 758  # poziom kół w alei serwisowej
PIT_X = 190

CAR = [
    "R.....................",
    "RR.......KK...........",
    "RRR....RRWWK..........",
    ".RRRRRRRRRRRRRR.......",
    ".RRRRRRRRRRRRRRRRRR...",
    "..RRRRRWWWWRRRRRRRRRR.",
    "...KKKKKKKKKKKKK...RRR",
    "......................",
    "......................",
]
WHEELS = ([".KKK.", "KCCCK", "KCGCK", "KCCCK", ".KKK."],
          [".KKK.", "KCGCK", "KGCGK", "KCGCK", ".KKK."])
CREW = ["..W.", ".RR.", "RRRR", "WWWW", ".PP.", "BBBB", "BBBB", ".BB.", ".K.K"]
SNOWMAN = ["..KKKK..", "..KKKK..", ".KKKKKK.", "..WWWW..", "..KWKO..", "..WWWW..",
           ".RRRRRR.", ".WWWWRW.", "WWWKWWWW", "WWWWWWWW", "WWWKWWWW", ".WWWWWW."]
SLEIGH = ["...................RR.....", "..................RRW.....", "B.B...B.B......R..WPP..R..",
          ".BB....BB......R.RRRRR.RR.", ".BBB...BBB.....RRRRRRRRRR.", "BBBBBBBBBBBYYYYYRRRRRRRR..",
          "..BBBB..BBBB....RRRRRRR...", "..B..B..B..B...Y.Y...Y.Y..", ".B....BB....B..YYYYYYYYYY."]
COLORS = {"R": RED, "K": BLACK, "W": SNOW, "G": MUTED, "P": "#f0c39b", "B": "#1f6feb",
          "O": "#ff9b50", "Y": YELLOW}


def read_methods(kind):
    """Nazwy z dekoratorów @registry.<kind>, bez wariantu 'none' i szablonu."""
    found = []
    for path in sorted(STEPS.glob("[!_]*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            for call in getattr(node, "decorator_list", []):
                if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                        and call.func.attr == kind):
                    name = ast.literal_eval(call.args[0])
                    if name != "none":
                        found.append(name)
    return found


STAGES = [
    ("DATA", BLUE, ["laps", "weather", "telemetry"]),
    ("LABELS", YELLOW, ["pit", "stay out"]),
    ("FEATURES", GREEN, read_methods("features")),
    ("EDA", "#39c5cf", read_methods("eda")),
    ("PREP", "#bc8cff", read_methods("preprocessing") + read_methods("balancing")),
    ("SELECTION", "#ff9b50", read_methods("selection")),
    ("MODELS", "#ff7eb6", read_methods("model")),
]
ROW_FRAMES = DRIVE + DROP
FINAL_START = len(STAGES) * ROW_FRAMES
TOTAL = FINAL_START + FINAL


def load_font(size):
    for name in ("consolab.ttf", "DejaVuSansMono-Bold.ttf", "Menlo.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise SystemExit("Brak czcionki o stałej szerokości, np. DejaVu Sans Mono.")


FONTS = {size: load_font(size) for size in (12, 13, 14, 16, 24, 46)}


def ease(value):
    value = min(1, max(0, value))
    return value * value * (3 - 2 * value)


def blend(first, second, share):
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (first, second))
    return "#" + "".join(f"{round(x + (y - x) * share):02x}" for x, y in zip(a, b))


def block(draw, x, y, width, height, fill):
    x, y = round(x), round(y)
    draw.rectangle((x, y, x + round(width) - 1, y + round(height) - 1), fill=fill)


def sprite(draw, rows, left, top, px=PX, **colors):
    colors = {**COLORS, **colors}
    for y, row in enumerate(rows):
        for x, key in enumerate(row):
            if key != ".":
                block(draw, round(left) + x * px, round(top) + y * px, px, px, colors[key])


# Ikony mają 64 x 26 pikseli. Pokazują ideę metody, a nie wyniki projektu.
def pulse(t, period):
    """Wartość 0..1..0 powtarzana co `period` klatek."""
    return .5 - .5 * math.cos(math.tau * t / period)


def icon_wave(draw, x, y, t, color):
    for i in range(16):
        height = 9 * math.sin((i + t) / 2) * math.cos((i + t) / 5)
        block(draw, x + i * 4, y + 11 + height, 4, 4, SNOW if i == 15 else color)


def icon_track(draw, x, y, t, color):
    draw.rounded_rectangle((x + 4, y + 2, x + 60, y + 24), 11, outline=color, width=4)
    angle = t / 4
    block(draw, x + 28 + 26 * math.cos(angle), y + 9 + 10 * math.sin(angle), 8, 8, SNOW)


def icon_weather(draw, x, y, t, color):
    sun = 3 * pulse(t, 20)
    draw.ellipse((x + 36 - sun, y - sun, x + 50 + sun, y + 14 + sun), fill=YELLOW)
    draw.rounded_rectangle((x + 10, y + 5, x + 44, y + 15), 5, fill=SNOW)
    for i in range(4):
        block(draw, x + 14 + i * 8, y + 16 + (t + i * 5) % 9, 3, 4, BLUE)


def icon_wheel(draw, x, y, t, color):
    sprite(draw, WHEELS[t // 2 % 2], x + 20, y + 1, px=5, C=RED)


def icon_swap(draw, x, y, t, color):
    phase = t % 30 / 30
    for shift, tone in ((0, RED), (.5, GREEN)):
        sprite(draw, WHEELS[t // 2 % 2], x + (phase + shift) % 1 * 60 - 8, y + 3, C=tone)


def icon_flag(draw, x, y, t, color):
    block(draw, x + 10, y, 3, 27, MUTED)
    for i in range(8):
        for j in range(3):
            block(draw, x + 13 + i * 5, y + 3 + j * 5 + 3 * math.sin(t / 2 - i), 5, 5,
                  SNOW if (i + j) % 2 else BLACK)


def icon_arrows(draw, x, y, t, color):
    for i in range(4):
        left = x + (i * 16 + t * 2) % 64
        draw.line([(left, y + 4), (left + 8, y + 13), (left, y + 22)], fill=color, width=4)


def icon_clock(draw, x, y, t, color):
    draw.ellipse((x + 19, y, x + 45, y + 26), outline=color, width=3)
    draw.line((x + 32, y + 13, x + 32 + 9 * math.cos(t / 4), y + 13 + 9 * math.sin(t / 4)),
              fill=SNOW, width=3)


def icon_corner(draw, x, y, t, color):
    path = [(x + 2, y + 22), (x + 18, y + 22), (x + 28, y + 4), (x + 38, y + 4),
            (x + 46, y + 22), (x + 62, y + 22)]
    draw.line(path, fill=color, width=4)
    position = t / 5 % (len(path) - 1)
    (ax, ay), (bx, by) = path[int(position)], path[int(position) + 1]
    share = position % 1
    block(draw, ax + (bx - ax) * share - 4, ay + (by - ay) * share - 4, 8, 8, SNOW)


def icon_history(draw, x, y, t, color):
    for i in range(8):
        height = 5 + i * 2.6 if i <= t // 3 % 11 else 2
        block(draw, x + i * 8, y + 26 - height, 6, height, color)


def icon_pin(draw, x, y, t, color):
    hop = 6 * abs(math.sin(t / 4))
    block(draw, x + 24, y + 23, 16, 3, MUTED)
    draw.polygon([(x + 24, y + 9 - hop), (x + 40, y + 9 - hop), (x + 32, y + 23 - hop)], fill=RED)
    draw.ellipse((x + 23, y + 1 - hop, x + 41, y + 17 - hop), fill=RED)
    block(draw, x + 29, y + 6 - hop, 6, 6, SNOW)


def icon_lengths(draw, x, y, t, color):
    for i, tone in enumerate((RED, YELLOW, SNOW)):
        block(draw, x, y + 1 + i * 9, 12 + 50 * pulse(t + i * 7, 34), 6, tone)


def icon_classes(draw, x, y, t, color):
    rng = random.Random(7)
    for i in range(16):
        side = i % 2
        spread = 1 - .75 * pulse(t, 40)
        cx = x + 14 + 36 * side + rng.uniform(-22, 22) * spread
        block(draw, cx, y + rng.uniform(0, 22), 4, 4, RED if side else color)


def icon_scale(draw, x, y, t, color):
    share = pulse(t, 36)
    for i in range(8):
        far = (0, 20, 4, 22, 9, 1, 17, 12)[i]
        block(draw, x + 2 + i * 8, y + far + (11 - far) * share, 5, 5, color)


def icon_boxplot(draw, x, y, t, color):
    block(draw, x + 4, y + 12, 44, 3, MUTED)
    draw.rectangle((x + 14, y + 3, x + 38, y + 23), fill=color)
    block(draw, x + 24, y + 3, 3, 21, SNOW)
    block(draw, x + 55, y + 11 - 10 * abs(math.sin(t / 4)), 6, 6, RED)


def icon_oversample(draw, x, y, t, color):
    for i in range(min(16, 1 + t // 2 % 20)):
        block(draw, x + i % 8 * 8, y + 3 + i // 8 * 12, 6, 8, color)


def icon_undersample(draw, x, y, t, color):
    gone = t // 2 % 20
    for i in range(16):
        order = i * 7 % 16
        if order >= min(12, gone):
            block(draw, x + i % 8 * 8, y + 3 + i // 8 * 12, 6, 8, color)


BARS = (24, 9, 18, 6, 26, 12, 21, 8)


def icon_kbest(draw, x, y, t, color):
    for i, height in enumerate(BARS):
        best = height > 15
        lift = 3 * pulse(t + i * 3, 14) if best else 0
        block(draw, x + i * 8, y + 26 - height + lift, 6, height - lift, color if best else BORDER)


def icon_eliminate(draw, x, y, t, color):
    gone = t // 5 % 7
    weakest = sorted(BARS)[:min(4, gone)]
    for i, height in enumerate(BARS):
        if height not in weakest:
            block(draw, x + i * 8, y + 26 - height, 6, height, color)
        else:
            block(draw, x + i * 8, y + 23, 6, 3, RED)


def icon_shrink(draw, x, y, t, color):
    penalty = 16 * pulse(t, 40)
    for i, height in enumerate(BARS):
        block(draw, x + i * 8, y + 26 - max(2, height - penalty), 6, max(2, height - penalty), color)


def icon_baseline(draw, x, y, t, color):
    block(draw, x, y + 12, 64, 4, color)
    block(draw, x + t * 2 % 58, y + 10, 8, 8, SNOW)


def icon_sigmoid(draw, x, y, t, color):
    def height(i):
        return y + 22 - 20 / (1 + math.exp(-(i - 32) / 6))
    draw.line([(x + i, height(i)) for i in range(0, 65, 4)], fill=color, width=4)
    i = 64 * pulse(t, 44)
    block(draw, x + i - 4, height(i) - 3, 8, 8, SNOW)


def icon_tree(draw, x, y, t, color):
    levels = [[(x + 32, y + 2)], [(x + 16, y + 12), (x + 48, y + 12)],
              [(x + 6 + i * 17, y + 23) for i in range(4)]]
    leaf = t // 12 * 3 % 4
    route = ((0, 0), (1, leaf // 2), (2, leaf))[:1 + t % 12 // 4]
    for depth in (1, 2):
        for i, point in enumerate(levels[depth]):
            draw.line((*levels[depth - 1][i // 2], *point), fill=MUTED, width=2)
    for depth, level in enumerate(levels):
        for i, (cx, cy) in enumerate(level):
            block(draw, cx - 4, cy - 3, 8, 7, SNOW if (depth, i) in route else color)


def icon_forest(draw, x, y, t, color):
    for i in range(3):
        cx, sway = x + 11 + i * 21, 3 * math.sin(t / 4 + i)
        block(draw, cx - 2, y + 21, 4, 5, "#a5744a")
        for level in range(3):
            draw.polygon([(cx + sway * (3 - level) / 3, y + level * 6), (cx - 5 - level * 2, y + 9 + level * 6),
                          (cx + 5 + level * 2, y + 9 + level * 6)], fill=GREEN)
        block(draw, cx - 2 + sway, y - 2, 4, 4, YELLOW if (t // 4 + i) % 2 else SNOW)


def icon_boosting(draw, x, y, t, color):
    steps = t // 4 % 9
    for i in range(min(6, steps + 1)):
        block(draw, x + i * 11, y + 22 - i * 4, 9, 4 + i * 4, SNOW if i == steps else color)


ICONS = {
    "laps": icon_track, "weather": icon_weather, "telemetry": icon_wave,
    "pit": icon_wheel, "stay out": icon_arrows,
    "tyres": icon_wheel, "race": icon_flag, "pace": icon_clock, "pace_history": icon_history,
    "corners": icon_corner, "context": icon_pin,
    "tyre_age": icon_history, "tyre_change": icon_swap, "stint_length": icon_lengths,
    "feature_vs_class": icon_classes,
    "standard": icon_scale, "robust": icon_boxplot, "oversample": icon_oversample,
    "undersample": icon_undersample,
    "kbest": icon_kbest, "rfe": icon_eliminate, "l1": icon_shrink, "tree_importance": icon_tree,
    "baseline": icon_baseline, "logistic": icon_sigmoid, "tree": icon_tree, "forest": icon_forest,
    "boosting": icon_boosting,
}


def row_top(row):
    return FIRST_TOP + row * PITCH


def make_gifts():
    """Prezenty na półkach wraz z klatką, w której bolid nad nimi przejeżdża."""
    gifts = []
    start, end = GUTTER + LABEL_WIDTH + 6, WIDTH - GUTTER
    for row, (_, color, methods) in enumerate(STAGES):
        slot = (end - start) / len(methods)
        for i, method in enumerate(methods):
            left, right = start + i * slot + 2, start + (i + 1) * slot - 2
            center = (left + right) / 2
            opened = next(f for f in range(row * ROW_FRAMES, TOTAL)
                          if (car_pose(f)[0] - center) * (-1 if row % 2 else 1) > 30)
            closed = TOTAL - CLOSING + row * 2 + i
            gifts.append({"row": row, "left": left, "right": right, "name": method,
                          "color": color, "opened": opened, "closed": closed,
                          "paper": LIGHTS[(row + i) % 4], "ribbon": SNOW, "seed": len(gifts)})
    return gifts


def car_pose(frame):
    """Środek bolidu, poziom kół, kierunek (1 w prawo, -1 w lewo) i kąt przechyłu."""
    left, right = 46, WIDTH - 46
    if frame < FINAL_START:
        row, local = divmod(frame, ROW_FRAMES)
        direction = -1 if row % 2 else 1
        start, end = (left, right) if direction == 1 else (right, left)
        ground = row_top(row)
        if local < DRIVE:
            if row == 0:
                start = -60
            x = start + (end - start) * local / DRIVE
            return x, ground - 2 * (local % 2), direction, 0
        share = (local - DRIVE) / DROP
        below = row_top(row + 1) if row + 1 < len(STAGES) else LANE_Y
        y = ground + (below - ground) * share ** 2 - 16 * math.sin(math.pi * share)
        tilt = 55 * math.sin(math.pi * share)
        return end, y, direction if share < .5 else -direction, tilt
    local = frame - FINAL_START
    if local < 20:
        return right + (PIT_X - right) * ease(local / 19), LANE_Y - 2 * (local % 2), -1, 0
    if local < 66:
        return PIT_X, LANE_Y, -1, 0
    return PIT_X - 330 * ((local - 66) / 14) ** 2, LANE_Y - 2 * (local % 2), -1, 0


def tyre_state(frame):
    """Kolor, zużycie 0..1 i uniesienie koła podczas wymiany."""
    local = frame - FINAL_START
    wear = min(1, frame / FINAL_START)
    if local >= 44:
        return GREEN, 0, max(0, (54 - local) * 5)
    color = blend(GREEN, YELLOW, wear * 2) if wear < .5 else blend(YELLOW, RED, wear * 2 - 1)
    return color, wear, max(0, (local - 34) * 5)


def draw_car(image, frame):
    x, y, direction, tilt = car_pose(frame)
    color, _, lift = tyre_state(frame)
    width, height = len(CAR[0]) * PX, len(CAR) * PX
    pad = 50
    layer = Image.new("RGBA", (width + 2 * pad, height + 2 * pad))
    pen = ImageDraw.Draw(layer)
    sprite(pen, CAR, pad, pad)
    parked = 20 <= frame - FINAL_START < 66
    for column in (2, 14):
        sprite(pen, WHEELS[0 if parked else frame % 2], pad + column * PX, pad + 4 * PX - lift, C=color)
    if not parked and not tilt:  # płomień z wydechu i śnieg spod kół
        rng = random.Random(frame)
        for length, y_offset, tone in ((26, 14, RED), (16, 16, YELLOW)):
            size = length * rng.uniform(.4, 1)
            block(pen, pad - size, pad + y_offset, size, 10 if tone == RED else 5, tone)
        for _ in range(6):
            block(pen, pad - rng.uniform(0, 34), pad + height - rng.uniform(4, 22), 4, 4, SNOW)
    if direction < 0:
        layer = layer.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if tilt:
        layer = layer.rotate(-tilt * direction, Image.Resampling.NEAREST)
    image.paste(layer, (round(x - layer.width / 2), round(y - height - pad)), layer)


def draw_gift(draw, gift, frame, car_x, car_row):
    left, right = gift["left"], gift["right"]
    width, center = right - left, (left + right) / 2
    top, bottom = row_top(gift["row"]), row_top(gift["row"]) + BOX_H
    is_open = gift["opened"] <= frame < gift["closed"]
    if car_row == gift["row"] and abs(car_x - center) < width / 2 + 20:
        top += 4  # ugina się pod bolidem
    local = frame - FINAL_START
    if is_open and 52 <= local < TOTAL - FINAL_START - CLOSING:  # fala radości po pit stopie
        hop = math.sin((local - 52) / 3.2 - center / 130 - gift["row"] * .5)
        top, bottom = top - max(0, hop) * 8, bottom - max(0, hop) * 8

    if not is_open:
        if (frame + gift["seed"] * 7) % 34 < 6:  # niecierpliwe podskakiwanie
            shake = 2 if frame % 2 else -2
            left, right, center = left + shake, right + shake, center + shake
        block(draw, left, top, width, bottom - top, blend(PANEL, gift["paper"], .75))
        for i, x in enumerate(range(round(left) + 6, round(right) - 6, 14)):
            block(draw, x, top + (16 if i % 2 else 26), 4, 4, gift["paper"])
        block(draw, left - 2, top, width + 4, 9, gift["paper"])
        block(draw, center - 4, top, 8, bottom - top, gift["ribbon"])
        for side in (-1, 1):  # kokarda
            block(draw, center + side * 8 - 5, top - 8, 10, 8, gift["ribbon"])
            block(draw, center + side * 8 - 2, top - 5, 4, 3, gift["paper"])
        return

    age = frame - gift["opened"]
    flash = max(0, 1 - age / 9)
    block(draw, left, top, width, bottom - top, gift["color"])
    block(draw, left + 2, top + 2, width - 4, bottom - top - 4,
          blend(blend(PANEL, gift["color"], .18), gift["color"], round(flash * 4) / 4))
    if 10 <= age < NAME_FRAMES:
        draw_name(draw, gift, center, (top + bottom) / 2 + 1, TEXT)
    elif age >= NAME_FRAMES:
        icon = ICONS.get(gift["name"], icon_wave)
        icon(draw, center - 32, top + 6, frame + gift["seed"] * 3, gift["color"])


def draw_name(draw, gift, x, y, fill):
    room = gift["right"] - gift["left"] - 6
    size = next((s for s in (16, 14, 13, 12) if FONTS[s].getlength(gift["name"]) <= room), 12)
    draw.text((x, y), gift["name"], font=FONTS[size], anchor="mm", fill=fill)


def draw_opening(draw, gift, frame):
    """Wieczko, konfetti i nazwa metody wyskakujące z prezentu. Rysowane nad bolidem."""
    age = frame - gift["opened"]
    if not 0 <= age < 16:
        return
    center, top = (gift["left"] + gift["right"]) / 2, row_top(gift["row"])
    width = gift["right"] - gift["left"]
    rng = random.Random(gift["seed"])
    for _ in range(16):
        x = center + rng.uniform(-7, 7) * age
        y = top - rng.uniform(4, 11) * age + .55 * age * age
        block(draw, x, y, 5, 5, rng.choice((*LIGHTS, SNOW)))
    if age < 9:
        y = top - 8 - 11 * age + .7 * age * age
        lean = rng.choice((-1, 1)) * age * 3
        draw.polygon([(center - width / 3, y + lean), (center + width / 3, y - lean),
                      (center + width / 3, y - lean + 8), (center - width / 3, y + lean + 8)],
                     fill=gift["paper"])
    if age < 10:
        y = top + BOX_H / 2 + 1 - 52 * math.sin(math.pi * age / 10)
        length = FONTS[14].getlength(gift["name"]) / 2 + 5
        block(draw, center - length, y - 11, 2 * length, 21, BLACK)
        draw_name(draw, gift, center, y, gift["color"])


def draw_shelf(draw, row, frame):
    name, color, _ = STAGES[row]
    top, bottom = row_top(row), row_top(row) + BOX_H
    left, right = GUTTER, WIDTH - GUTTER
    active = row * ROW_FRAMES <= frame < (row + 1) * ROW_FRAMES
    reached = frame >= row * ROW_FRAMES and frame < TOTAL - CLOSING + row * 2

    block(draw, left - 4, bottom, right - left + 8, 5, SNOW)
    for i, x in enumerate(range(left, right, 22)):  # migające lampki pod półką
        lit = (i + frame // 5) % 4
        block(draw, x + 6, bottom + 8 + 2 * (i % 2), 5, 6, LIGHTS[i % 4] if lit < 2 else BORDER)

    # Lodowa rampa po stronie, z której bolid wjeżdża na półkę.
    ramp = 0 if row % 2 == 0 else WIDTH - GUTTER + 4
    block(draw, ramp, top, GUTTER - 4, 7, SNOW)
    for i in range(6):
        melt = 3 * math.sin(frame / TOTAL * math.tau * 4 + i)
        block(draw, ramp + 5 + i * 12, top + 7, 5, 6 + (i * 5) % 11 + melt, "#a5d6ff")

    glow = color if active else blend(PANEL, color, .22) if reached else PANEL
    block(draw, left, top, LABEL_WIDTH, BOX_H, color if reached else BORDER)
    block(draw, left + 2, top + 2, LABEL_WIDTH - 4, BOX_H - 4, glow)
    draw.text((left + LABEL_WIDTH / 2, top + BOX_H / 2 + 1), name, font=FONTS[13], anchor="mm",
              fill=BLACK if active else color if reached else MUTED)


def draw_header(draw, frame):
    flight = frame * 2 / TOTAL % 1  # sanie nadlatują z prawej i wzbijają się przed tytułem
    sleigh_y = 14 + 6 * math.sin(frame / 5) - 90 * max(0, flight - .75) * 4
    sprite(draw, SLEIGH, WIDTH + 40 - 640 * flight, sleigh_y, px=3, B="#a5744a")
    draw.text((24, 34), "F1 PIT STOP PREDICTION", font=FONTS[24], anchor="lm", fill=RED)
    color, wear, _ = tyre_state(frame)
    sprite(draw, WHEELS[frame // 2 % 2], WIDTH - 164, 38, C=color)
    for i in range(10):
        block(draw, WIDTH - 138 + i * 12, 43, 9, 12,
              color if i < max(1, round(wear * 10)) else BORDER)


def draw_lane(draw, frame):
    local = frame - FINAL_START
    block(draw, 0, LANE_Y - 18, WIDTH, HEIGHT - LANE_Y + 18, ROAD)
    for x in range(0, WIDTH, 24):
        block(draw, x, HEIGHT - 8, 24, 8, RED if x // 24 % 2 else SNOW)
    block(draw, PIT_X - 62, LANE_Y + 2, 124, 4, YELLOW)

    # Bałwan macha flagą w szachownicę.
    sprite(draw, SNOWMAN, WIDTH - 62, LANE_Y - 46 - (2 if frame // 4 % 2 else 0))
    for i in range(6):
        for j in range(4):
            wave = 3 * math.sin(frame / 2 - i)
            block(draw, WIDTH - 104 + i * 6, LANE_Y - 60 + j * 6 + wave, 6, 6,
                  SNOW if (i + j) % 2 else BLACK)
    block(draw, WIDTH - 68, LANE_Y - 60, 3, 50, MUTED)

    # Mechanicy czekają cały wyścig, a podczas wymiany podskakują.
    working = 32 <= local < 56
    for i, offset in enumerate((-76, 60)):
        hop = 7 * abs(math.sin(frame / 1.6 + i)) if working else 2 * ((frame // 6 + i) % 2)
        sprite(draw, CREW, PIT_X + offset, LANE_Y - 36 - hop)

    middle = 590
    if local < 32:  # pięć świateł startowych zapala się w trakcie jazdy i gaśnie przy decyzji
        lit = 5 * frame // FINAL_START if local < 24 else 0
        block(draw, middle - 125, 686, 250, 44, BLACK)
        for i in range(5):
            on = i < lit and (local < 0 or local // 3 % 2 == 0)
            x = middle - 100 + i * 50
            draw.ellipse((x - 15, 693, x + 15, 723), fill=RED if on else BORDER)
    else:
        draw.text((middle, 708 - 6 * abs(math.sin((local - 32) / 3))), "BOX, BOX!",
                  font=FONTS[46], anchor="mm", fill=RED if local // 4 % 2 else YELLOW)
    for burst, (x, start) in enumerate(((400, 34), (780, 40), (330, 50), (820, 56), (420, 66), (760, 72))):
        age = local - start
        if 0 <= age < 13:  # fajerwerki
            for i in range(14):
                angle = math.tau * i / 14
                block(draw, x + math.cos(angle) * age * 5,
                      704 + math.sin(angle) * age * 3.4 + age * age * .15, 5, 5,
                      LIGHTS[(burst + i) % 4])


def make_flakes():
    """Każdy płatek robi całkowitą liczbę obiegów na pętlę, więc GIF zapętla się bez skoku."""
    rng = random.Random(2025)
    return [(rng.uniform(0, WIDTH), rng.uniform(0, HEIGHT), *rng.choice([(2, 2), (3, 3), (4, 4)]),
             rng.uniform(0, math.tau)) for _ in range(130)]


def draw_snow(draw, flakes, frame):
    phase = frame / TOTAL
    for x, y, size, falls, shift in flakes:
        x = (x + 16 * math.sin(math.tau * phase * falls * 2 + shift)) % WIDTH
        y = (y + HEIGHT * falls * phase) % HEIGHT
        block(draw, x, y, size, size, SNOW if size > 2 else MUTED)


def render(frame, flakes, gifts):
    image = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    draw_snow(draw, flakes, frame)  # pod spodem, żeby śnieg nie zasłaniał nazw
    draw_header(draw, frame)
    draw_lane(draw, frame)
    for row in range(len(STAGES)):
        draw_shelf(draw, row, frame)
    car_row = frame // ROW_FRAMES if frame % ROW_FRAMES < DRIVE else None
    for gift in gifts:
        draw_gift(draw, gift, frame, car_pose(frame)[0], car_row)
    draw_car(image, frame)
    for gift in gifts:
        draw_opening(draw, gift, frame)
    return image


def make_palette(frames):
    """Wspólna paleta: bez migotania, a główne kolory są dokładne."""
    stage_colors = [color for _, color, _ in STAGES]
    exact = [BACKGROUND, PANEL, BORDER, ROAD, TEXT, MUTED, *COLORS.values(), *LIGHTS, "#a5d6ff",
             "#a5744a", *stage_colors, *(blend(PANEL, c, .22) for c in stage_colors),
             *(blend(PANEL, c, .18) for c in stage_colors), *(blend(PANEL, c, .75) for c in LIGHTS)]
    exact = list(dict.fromkeys(exact))
    samples = frames[::TOTAL // 8]
    sheet = Image.new("RGB", (WIDTH, HEIGHT * len(samples)))
    for i, sample in enumerate(samples):
        sheet.paste(sample, (0, i * HEIGHT))
    spare = 128 - len(exact)
    colors = [int(color[i:i + 2], 16) for color in exact for i in (1, 3, 5)]
    palette = Image.new("P", (1, 1))
    palette.putpalette(colors + sheet.quantize(spare).getpalette()[:3 * spare])
    return palette


def save_gif(frames):
    """Zapisuje tylko zmienione piksele, resztę jako przezroczyste. Plik jest dużo mniejszy."""
    transparent = 255
    header = frames[0].copy()
    header.putpalette((frames[0].getpalette() + [0] * 768)[:768])
    output = bytearray(b"GIF89a" + struct.pack("<HHBBB", WIDTH, HEIGHT, 0xF7, 0, 0))
    output += bytes(header.getpalette()) + b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    previous = None
    for frame in frames:
        box, patch = (0, 0, WIDTH, HEIGHT), frame
        if previous is not None:
            changed = ImageChops.difference(Image.frombytes("L", frame.size, frame.tobytes()),
                                            Image.frombytes("L", frame.size, previous.tobytes()))
            box = changed.getbbox() or (0, 0, 1, 1)
            mask = changed.crop(box).point(lambda value: 255 if value else 0)
            patch = Image.new("P", mask.size, transparent)
            patch.paste(Image.frombytes("P", mask.size, frame.crop(box).tobytes()), (0, 0), mask)
        output += b"\x21\xf9\x04" + struct.pack("<BHBB", 0x05, FRAME_MS // 10, transparent, 0)
        for chunk in GifImagePlugin.getdata(patch, box[:2]):
            output += chunk
        previous = frame
    OUTPUT.write_bytes(bytes(output) + b";")


def main():
    flakes, gifts = make_flakes(), make_gifts()
    frames = [render(frame, flakes, gifts) for frame in range(TOTAL)]
    palette = make_palette(frames)
    frames = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    save_gif(frames)
    print(f"{OUTPUT.relative_to(ROOT)}: {TOTAL} klatek, {TOTAL * FRAME_MS / 1000:.0f} s, "
          f"{OUTPUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
