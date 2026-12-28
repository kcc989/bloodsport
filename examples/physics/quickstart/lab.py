"""Native workshop. Use --capture for the same SDL software surface offscreen."""
import ctypes as c
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import sys

capture = "--capture" in sys.argv
if capture:
    os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame as pg

os.chdir(Path(__file__).resolve().parent)
app = c.CDLL("./workshop.so")
app.workshop_lab.argtypes = [c.c_float, c.c_uint32, c.c_float, c.c_void_p, c.c_size_t]
app.blood_thread_leave.restype = None
pg.display.init()
pg.font.init()
screen = pg.display.set_mode((1100, 660))
pg.display.set_caption("Bloodsport   /   Motion workshop")
ink, paper, muted = "#142b35", "#f4f2e9", "#50656a"
aqua, gold, grid = "#64e2cc", "#ffb267", "#304b55"
brake, turn, wall = 12, 90, True
frame, playing = 0, True


def simulate():
    data = (c.c_float * 3120)()
    if app.workshop_lab(brake, wall, math.radians(turn), data, len(data)) != 240:
        raise RuntimeError("workshop replay")
    return [data[i:i+13] for i in range(0, len(data), 13)]


@lru_cache(None)
def font(size, bold):
    return pg.font.SysFont("dejavusans", size, bold=bold)


def text(x, y, label, size=15, color=ink, bold=False):
    screen.blit(font(size, bold).render(label, True, color), (x, y))


def box(x, y, w, h, color, radius=10):
    pg.draw.rect(screen, color, (x, y, w, h), border_radius=radius)


def line(a, b, color, width=1):
    pg.draw.line(screen, color, a, b, width)


def pos(row):
    return round(86+60*row[0]), round(208+60*row[5])


def draw():
    row = trace[frame]
    screen.fill(paper)
    text(34, 19, "BLOODSPORT    /    PHYSICS", 13, muted, True)
    text(32, 40, "Motion workshop", 32, ink, True)
    text(879, 48, f"60 Hz     {frame+1:03} / 240", 17, muted, True)
    box(32, 99, 710, 314, ink)
    box(758, 99, 310, 314, ink)
    text(54, 116, "01    TRAVEL   /   TOP", 14, aqua, True)
    text(780, 116, "02    ARM   /   FRONT", 14, gold, True)
    for x in range(86, 707, 60):
        line((x, 150), (x, 374), grid)
    for y in range(148, 375, 60):
        line((53, y), (721, y), grid)
    for i in range(0, 11, 2):
        text(82+60*i, 381, str(i), 12, paper)
    text(619, 116, "1 m grid", 14, paper)
    if wall and 90 <= frame < 180:
        box(410, 163, 12, 90, gold, 3)
        text(432, 170, "Barrier", 14, gold, True)
    for i in range(0, 240, 3):
        pg.draw.circle(screen, "#749fa4", pos(trace[i]), 3)
    if frame:
        pg.draw.lines(screen, aqua, False, [pos(r) for r in trace[:frame+1]], 5)
    x, y = pos(row)
    pg.draw.circle(screen, aqua, (x, y), 15)
    pg.draw.circle(screen, ink, (x, y), 9)
    line((x, y), (x+row[7]*24, y+row[8]*24), paper, 4)
    text(55, 325, f"Speed   {math.hypot(row[1], row[6]):.2f} m/s", 17, paper, True)
    text(55, 351, f"Stop distance   {trace[89][0]-trace[59][0]:.3f} m", 14, paper)
    pivot = (913, 167)
    joint = (913+row[9]*90, 437-row[10]*90)
    tip = (913+row[11]*90, 437-row[12]*90)
    line(pivot, (913, 352), grid, 2)
    box(872, 150, 82, 17, muted, 4)
    for r in trace[max(0, frame-56):frame:2]:
        pg.draw.circle(screen, "#a47957", (913+r[11]*90, 437-r[12]*90), 2)
    for a, b in [(pivot, joint), (joint, tip)]:
        line(a, b, gold, 15)
    for pt in [pivot, joint, tip]:
        pg.draw.circle(screen, paper, pt, 11)
        pg.draw.circle(screen, ink, pt, 6)
    text(781, 374, f"Upper hinge    {math.degrees(row[3]):+.1f}°", 16, paper, True)
    for x, title, value in [(32, "Braking", f"{brake} m/s²"), (390, "Turn rate", f"{turn}°/s")]:
        text(x, 439, title, 17, ink, True)
        text(x+187, 439, value, 17)
        for dx, symbol in [(0, "−"), (243, "+")]:
            box(x+dx, 476, 49, 38, ink)
            text(x+16+dx, 479, symbol, 21, paper, True)
        portion = (brake-6)/6 if x==32 else (turn-60)/120
        line((x+65,495),(x+227,495),"#c1cdca",5)
        pg.draw.circle(screen, ink, (x+65+162*portion,495), 9)
    text(758, 439, "Stream barrier", 17, ink, True)
    box(758, 476, 310, 38, gold if wall else "#dce3de")
    text(778, 484, "On    /    1.5 to 3 s" if wall else "Off    /    clear lane", 16, ink, True)
    box(32, 548, 122, 44, ink)
    text(62, 558, "Pause" if playing else "Play", 17, paper, True)
    line((184,570),(960,570),"#bcc9c6",6)
    px = 184+776*frame/239
    line((184,570),(px,570),"#1c8477",6)
    pg.draw.circle(screen,ink,(px,570),9)
    text(988,558,f"{(frame+1)/60:.2f} s",17)
    text(33,613,"Space   play / pause        ← →   step        B   barrier        R   restart        Click timeline to seek",15,muted)
    pg.display.flip()


def control(event):
    global playing, frame, brake, turn, wall, trace
    old = brake, turn, wall
    if event.type == pg.KEYDOWN:
        if event.key == pg.K_SPACE:
            playing = not playing
        if event.key == pg.K_b:
            wall = not wall
        if event.key == pg.K_r:
            frame = 0
        if event.key in (pg.K_LEFT, pg.K_RIGHT):
            playing = False
            frame = (frame + (1 if event.key == pg.K_RIGHT else -1)) % 240
    elif event.type == pg.MOUSEBUTTONDOWN:
        x, y = event.pos
        if 476 <= y <= 514:
            for origin, low, steps, step in [(32, 6, 6, 1), (390, 60, 12, 10)]:
                dx = x-origin
                if 0 <= dx <= 292:
                    value = brake if origin == 32 else turn
                    if dx <= 49 or dx >= 243:
                        value = max(low, min(low+steps*step, value + (step if dx>49 else -step)))
                    else:
                        value = low + step*round(steps*max(0,min(1,(dx-65)/162)))
                    if origin == 32:
                        brake = value
                    else:
                        turn = value
            if 758 <= x <= 1068:
                wall = not wall
        if 548 <= y <= 592:
            if 32 <= x <= 154:
                playing = not playing
            if 184 <= x <= 960:
                frame, playing = round((x-184)*239/776), False
    if old != (brake, turn, wall):
        trace = simulate()


if app.blood_thread_enter() != 0:
    raise RuntimeError("native initialization")
try:
    trace = simulate()
    if capture:
        cases = []
        for name, clicks, index in [("barrier", [], 158), ("turn", [(97,495),(617,495),(855,490)], 216)]:
            for point in clicks:
                control(pg.event.Event(pg.MOUSEBUTTONDOWN, pos=point))
            frame, playing = index, False
            draw()
            pg.image.save(screen, f"native-{name}.png")
            cases.append([brake, turn, wall, trace])
        Path("reference.json").write_text(json.dumps(cases))
    else:
        clock = pg.time.Clock()
        running = True
        while running:
            for event in pg.event.get():
                if event.type == pg.QUIT:
                    running = False
                control(event)
            draw()
            clock.tick(60)
            if playing:
                frame = (frame+1) % 240
finally:
    app.blood_thread_leave()
    pg.quit()
