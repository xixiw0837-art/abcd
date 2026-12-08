#!/usr/bin/env python3
"""Faceless stick-figure video generator (MS Paint style).

Usage:
  # 1) Draft from the script alone (timestamps estimated, silent video):
  python3 make_video.py script.txt

  # 2) Final, straight from your recording (pauses between sentences are used to align):
  python3 make_video.py script.txt --audio narration.m4a

  # 3) Or with an SRT exported from TurboScribe:
  python3 make_video.py narration.srt --audio narration.mp3

Outputs go to ./out/: frames/*.png, timeline.srt, video.mp4, thumbnail.png
"""
import argparse, math, os, random, re, shutil, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
INK = (20, 20, 20)
RED, GREEN, YELLOW, BLUE, BROWN, PINK = (230, 50, 50), (40, 170, 70), (250, 205, 40), (60, 120, 230), (140, 90, 50), (245, 150, 170)


# ---------------------------------------------------------------- timeline
def parse_srt(text):
    def t(s):
        h, m, rest = s.strip().replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(rest)
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [l for l in block.strip().splitlines() if l.strip()]
        for i, l in enumerate(lines):
            if "-->" in l:
                a, b = l.split("-->")
                cues.append((t(a), t(b), " ".join(lines[i + 1:])))
                break
    return cues


def estimate_from_script(text, cps=4.2, gap=0.5):
    cues, now = [], 0.0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        dur = max(2.0, len(line) / cps) + gap
        cues.append((now, now + dur, line))
        now += dur
    return cues


def split_long(cues, max_len=3.0):
    """Keep visuals moving: split cues longer than max_len seconds (variant index added)."""
    out = []
    for a, b, txt in cues:
        n = max(1, math.ceil((b - a) / max_len))
        step = (b - a) / n
        for k in range(n):
            out.append((a + k * step, a + (k + 1) * step, txt, k))
    return out


def fmt(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def align_to_audio(lines, audio, noise_db=-35, min_sil=0.25):
    """Align known script lines to a narration file using the pauses between sentences."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", audio], capture_output=True, text=True, check=True).stdout)
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", audio, "-af",
                          f"silencedetect=noise={noise_db}dB:d={min_sil}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    sils = list(zip(starts, ends + [dur] * (len(starts) - len(ends))))
    lead = sils[0][1] if sils and sils[0][0] < 0.05 else 0.0
    tail = sils[-1][0] if sils and sils[-1][1] >= dur - 0.05 else dur
    inner = [(a, b) for a, b in sils if a > lead + 0.1 and b < tail - 0.1]
    weights = [len(l) for l in lines]
    total, acc, cuts, used = sum(weights), 0, [], set()
    for w in weights[:-1]:
        acc += w
        expect = lead + (tail - lead) * acc / total
        prev = cuts[-1] if cuts else lead
        cands = [(abs((a + b) / 2 - expect) - 0.5 * (b - a), i) for i, (a, b) in enumerate(inner)
                 if i not in used and (a + b) / 2 > prev + 0.6]
        if cands:
            _, i = min(cands)
            used.add(i)
            cuts.append((inner[i][0] + inner[i][1]) / 2)
        else:
            cuts.append(max(expect, prev + 0.6))
    bounds = [0.0] + cuts + [dur]
    print(f"audio {dur:.1f}s, {len(inner)} pauses found, {len(lines)} lines aligned")
    return [(bounds[k], bounds[k + 1], lines[k]) for k in range(len(lines))]


# ---------------------------------------------------------------- wobbly paint
class Paint:
    def __init__(self, seed):
        self.img = Image.new("RGB", (W, H), "white")
        self.d = ImageDraw.Draw(self.img)
        self.r = random.Random(seed)

    def j(self, v, amt=3):
        return v + self.r.uniform(-amt, amt)

    def line(self, pts, w=7, c=INK):
        pts = [(self.j(x), self.j(y)) for x, y in pts]
        self.d.line(pts, fill=c, width=w, joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=c)

    def circle(self, cx, cy, r, fill=None, w=7, c=INK):
        pts = []
        off = self.r.uniform(0, 6.28)
        for i in range(41):
            a = off + i / 40 * 6.4
            rr = r + self.r.uniform(-2, 2)
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        if fill:
            self.d.polygon(pts, fill=fill)
        self.d.line(pts, fill=c, width=w, joint="curve")

    def rect(self, x0, y0, x1, y1, fill=None, w=7):
        if fill:
            self.d.rectangle([x0, y0, x1, y1], fill=fill)
        self.line([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], w)

    def text(self, s, x, y, size=60, c=INK, anchor="mm"):
        f = ImageFont.truetype(FONT, size)
        self.d.text((x, y), s, font=f, fill=c, anchor=anchor)

    # ---- characters & props
    def stick(self, x, y, pose="stand", mood="smile", s=1.0):
        """x,y = feet centre. Height ~ 420*s."""
        hy = y - 360 * s
        self.circle(x, hy, 55 * s, fill="white")
        ey = hy - 10 * s
        self.d.ellipse([x - 22 * s, ey - 6, x - 12 * s, ey + 6], fill=INK)
        self.d.ellipse([x + 12 * s, ey - 6, x + 22 * s, ey + 6], fill=INK)
        my = hy + 22 * s
        if mood == "smile":
            self.d.arc([x - 25 * s, my - 20 * s, x + 25 * s, my + 10 * s], 20, 160, fill=INK, width=6)
        elif mood == "sad":
            self.d.arc([x - 25 * s, my, x + 25 * s, my + 30 * s], 200, 340, fill=INK, width=6)
        elif mood == "shock":
            self.circle(x, my + 5 * s, 12 * s, fill=INK, w=4)
        else:
            self.line([(x - 18 * s, my + 5), (x + 18 * s, my + 5)], 6)
        neck, hip = hy + 55 * s, y - 120 * s
        self.line([(x, neck), (x, hip)])
        self.line([(x, hip), (x - 55 * s, y)])
        self.line([(x, hip), (x + 55 * s, y)])
        sh = neck + 40 * s
        arms = {
            "stand": [(-70, 130), (70, 130)],
            "up": [(-90, -110), (90, -110)],
            "point": [(-60, 130), (150, -30)],
            "hold": [(-90, 40), (90, 40)],
            "sad": [(-40, 150), (40, 150)],
            "think": [(-70, 130), (25, -55)],
        }[pose]
        for dx, dy in arms:
            self.line([(x, sh), (x + dx * s, sh + dy * s)])
        return {"lhand": (x + arms[0][0] * s, sh + arms[0][1] * s),
                "rhand": (x + arms[1][0] * s, sh + arms[1][1] * s), "head": (x, hy)}

    def coin(self, x, y, r=45):
        self.circle(x, y, r, fill=YELLOW)
        self.text("¥", x, y, int(r * 1.2))

    def coins(self, x, y, n):
        for i in range(n):
            self.circle(x, y - i * 22, 50, fill=YELLOW, w=5)
        self.text("¥", x, y - (n - 1) * 22, 50)

    def cup(self, x, y):
        self.d.polygon([(x - 60, y - 140), (x - 45, y), (x + 45, y), (x + 60, y - 140)], fill=BROWN)
        self.line([(x - 60, y - 140), (x - 45, y), (x + 45, y), (x + 60, y - 140), (x - 60, y - 140)])
        self.d.arc([x + 40, y - 120, x + 110, y - 40], 270, 90, fill=INK, width=7)
        for k in (-25, 0, 25):
            self.line([(x + k, y - 170), (x + k + 10, y - 200), (x + k, y - 230)], 5, (150, 150, 150))

    def phone(self, x, y, label=""):
        self.rect(x - 90, y - 160, x + 90, y + 160, fill=(235, 240, 255))
        self.circle(x, y + 135, 10, w=4)
        if label:
            self.text(label, x, y - 20, 44)

    def cart(self, x, y, items=3):
        self.line([(x - 170, y - 170), (x - 130, y - 170), (x - 90, y), (x + 130, y), (x + 160, y - 120), (x - 115, y - 120)])
        self.circle(x - 70, y + 35, 22, fill="white")
        self.circle(x + 110, y + 35, 22, fill="white")
        cols = [RED, BLUE, GREEN, PINK, YELLOW]
        for i in range(items):
            bx = x - 90 + (i % 4) * 55
            by = y - 160 - (i // 4) * 60
            self.rect(bx, by, bx + 50, by + 50, fill=cols[i % 5], w=5)

    def piggy(self, x, y):
        self.circle(x, y, 120, fill=PINK)
        self.circle(x + 120, y - 10, 40, fill=PINK)
        self.d.ellipse([x + 110, y - 22, x + 120, y - 8], fill=INK)
        self.d.ellipse([x + 128, y - 22, x + 138, y - 8], fill=INK)
        self.line([(x - 60, y + 100), (x - 60, y + 150)])
        self.line([(x + 60, y + 100), (x + 60, y + 150)])
        self.line([(x - 30, y - 120), (x + 30, y - 120)], 10)
        self.d.ellipse([x + 50, y - 50, x + 62, y - 38], fill=INK)

    def bulb(self, x, y):
        self.circle(x, y, 80, fill=YELLOW)
        self.rect(x - 35, y + 75, x + 35, y + 125, fill=(180, 180, 180))
        for a in range(0, 360, 45):
            r = math.radians(a)
            self.line([(x + 110 * math.cos(r), y + 110 * math.sin(r)), (x + 150 * math.cos(r), y + 150 * math.sin(r))], 6)

    def calendar(self, x, y):
        self.rect(x - 150, y - 130, x + 150, y + 130, fill="white")
        self.rect(x - 150, y - 130, x + 150, y - 70, fill=RED)
        for r in range(3):
            for c in range(5):
                self.d.rectangle([x - 125 + c * 52, y - 50 + r * 55, x - 95 + c * 52, y - 25 + r * 55], fill=(200, 200, 200))

    def arrow_up(self, x0, y0, x1, y1, c=GREEN):
        self.line([(x0, y0), (x1, y1)], 12, c)
        a = math.atan2(y1 - y0, x1 - x0)
        for s in (2.5, -2.5):
            self.line([(x1, y1), (x1 - 60 * math.cos(a + s / 3), y1 - 60 * math.sin(a + s / 3))], 12, c)

    def snowball(self, x, y, r):
        self.line([(x - 420, y + r), (x + 300, y + r)], 7, (150, 180, 220))
        for k, rr in enumerate((r * 0.3, r * 0.55)):
            self.circle(x - 330 + k * 130, y + r - rr, rr, fill=(240, 248, 255))
        self.circle(x + 120, y, r, fill=(240, 248, 255))
        self.text("¥", x + 120, y, int(r * 0.9), BLUE)

    def clock(self, x, y, r=150):
        self.circle(x, y, r, fill="white")
        for k in range(12):
            a = math.radians(k * 30)
            self.line([(x + r * 0.8 * math.cos(a), y + r * 0.8 * math.sin(a)),
                       (x + r * 0.92 * math.cos(a), y + r * 0.92 * math.sin(a))], 5)
        self.line([(x, y), (x, y - r * 0.7)], 9)
        self.line([(x, y), (x + r * 0.5, y + r * 0.2)], 9)

    def umbrella(self, x, y):
        self.d.pieslice([x - 220, y - 200, x + 220, y + 120], 180, 360, fill=BLUE)
        self.d.arc([x - 220, y - 200, x + 220, y + 120], 180, 360, fill=INK, width=7)
        self.line([(x - 220, y - 40), (x + 220, y - 40)])
        self.line([(x, y - 200), (x, y + 70)])
        self.d.arc([x, y + 35, x + 70, y + 105], 0, 180, fill=INK, width=7)
        for k in range(6):
            dx = -300 + k * 120
            self.line([(x + dx, y - 270 + (k % 2) * 30), (x + dx - 20, y - 225 + (k % 2) * 30)], 5, BLUE)

    def pie(self, x, y, r=230, hi=None):
        parts = [(50, GREEN, "必需 50%"), (30, YELLOW, "想要 30%"), (20, PINK, "存钱 20%")]
        a0 = -90
        for k, (pct, col, lbl) in enumerate(parts):
            a1 = a0 + pct * 3.6
            off = 30 if hi == k else 0
            mid = math.radians((a0 + a1) / 2)
            cx, cy = x + off * math.cos(mid), y + off * math.sin(mid)
            self.d.pieslice([cx - r, cy - r, cx + r, cy + r], a0, a1, fill=col, outline=INK, width=7)
            self.text(lbl, x + (r + 170) * math.cos(mid), y + (r + 95) * math.sin(mid), 52,
                      RED if hi == k else INK)
            a0 = a1

    def house(self, x, y):
        self.rect(x - 150, y - 200, x + 150, y, fill=(250, 235, 210))
        self.d.polygon([(x - 190, y - 200), (x, y - 360), (x + 190, y - 200)], fill=RED)
        self.line([(x - 190, y - 200), (x, y - 360), (x + 190, y - 200)])
        self.rect(x - 40, y - 110, x + 40, y, fill=BROWN, w=5)

    def basket(self, x, y):
        cols = [RED, BLUE, GREEN, YELLOW, PINK, (160, 100, 220)]
        for k in range(9):
            self.circle(x - 130 + (k % 5) * 65, y - 120 - (k // 5) * 60, 32, fill=cols[k % 6], w=4)
        self.d.polygon([(x - 200, y - 110), (x + 200, y - 110), (x + 150, y + 60), (x - 150, y + 60)], fill=(210, 170, 110))
        self.line([(x - 200, y - 110), (x + 200, y - 110), (x + 150, y + 60), (x - 150, y + 60), (x - 200, y - 110)])
        for k in (-1, 0, 1):
            self.line([(x - 180, y - 60 + k * 45 + 45), (x + 180, y - 60 + k * 45 + 45)], 4)

    def wave(self, x, y):
        pts = [(x - 330 + i * 12, y - 60 * math.sin(i / 6) - i * 3) for i in range(56)]
        self.line(pts, 10, BLUE)

    def compare_bars(self, x, y, a_lbl, b_lbl, ratio):
        self.rect(x - 220, y - 420, x - 60, y, fill=GREEN)
        self.rect(x + 60, y - int(420 * ratio), x + 220, y, fill=(180, 180, 180))
        self.text(a_lbl, x - 140, y - 470, 56, GREEN)
        self.text(b_lbl, x + 140, y - int(420 * ratio) - 50, 56)
        self.text("30年", x - 140, y + 50, 46)
        self.text("20年", x + 140, y + 50, 46)

    def big_x(self, x, y, r=90):
        self.line([(x - r, y - r), (x + r, y + r)], 18, RED)
        self.line([(x + r, y - r), (x - r, y + r)], 18, RED)

    def box(self, x, y):
        self.rect(x - 80, y - 80, x + 80, y + 40, fill=(210, 170, 110))
        self.line([(x - 80, y - 20), (x + 80, y - 20)], 5)


# ---------------------------------------------------------------- scenes
CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}


def scene_for(text):
    rules = [
        (r"点个订阅|下期|我们下期见", "subscribe"),
        (r"晚十年|差了将近", "compare"), (r"复利|滚雪球|生利息|雪球", "snowball"),
        (r"时间长|越早|别中途", "clock"), (r"备用金|应急|失业|生病|七千五", "umbrella"),
        (r"定投|固定日期", "dca"), (r"指数基金|分散", "basket"), (r"波动|亏钱", "wave"),
        (r"五零三零|分成三份|这个公式", "pie"), (r"百分之五十|必需|两千五|房租", "need"),
        (r"百分之三十|想要|聚餐|一千五", "want"), (r"百分之二十，用来|一千块，工资", "save20"),
        (r"三十六万|六十九万|三十三万|自己赚|收益百分之四|一千块", "money_big"),
        (r"收藏", "bookmark"), (r"月月光", "broke"), (r"让它自己长大|三件事|普通人", "idea"),
        (r"只存一百块", "piggy"), (r"第.个陷阱", "trap"), (r"咖啡|拿铁", "coffee"), (r"一年|七千|多少|长大|看起来不多|重复的小钱", "grow"),
        (r"续费|会员|订阅你|云盘|健身", "subs"), (r"手机|关掉", "phone_x"), (r"满减|多买|省了", "cart"),
        (r"分期|利息|负担|两百块", "installment"), (r"情绪|心情|快递|快乐", "mood"), (r"方法|怎么办", "idea"),
        (r"存起来|先存|百分之", "piggy"), (r"点个订阅|下期", "subscribe"), (r"工资|月底|一分不剩", "broke"),
        (r"溜走|没注意", "leak"), (r"三分钟|讲清楚", "list"), (r"真正能花", "wallet"),
    ]
    for pat, name in rules:
        if re.search(pat, text):
            return name
    return "think"


def draw_scene(p, name, text, variant):
    flip = variant % 2 == 1
    fx = 1350 if flip else 560          # figure position alternates for motion
    px = 560 if flip else 1350          # prop position
    base = 860
    if name == "trap":
        m = re.search(r"第(.)个", text)
        n = CN_NUM.get(m.group(1), "?") if m else "?"
        p.d.ellipse([px - 260, base - 40, px + 260, base + 60], fill=INK)
        p.stick(px, base - 40, "up", "shock", 0.9)
        p.text(f"陷阱 #{n}", fx, 430, 150, RED)
    elif name == "coffee":
        p.stick(fx, base, "hold", "smile")
        p.cup(px, base - 80)
        p.text("¥20", px, base - 360, 110, RED)
    elif name == "grow":
        p.stick(fx, base, "up" if variant % 2 == 0 else "point", "shock")
        for i, n in enumerate([2, 4, 7, 11]):
            p.coins(px - 270 + i * 180, base - 20, n)
        p.arrow_up(px - 300, base - 330, px + 260, base - 560)
        if "七千" in text:
            p.text("¥7300 / 年", px, 220, 110, RED)
    elif name == "subs":
        p.stick(fx, base, "sad", "sad")
        p.phone(px, base - 300, "会员")
        for k, lbl in enumerate(["-¥25", "-¥15", "-¥30"]):
            p.text(lbl, px + 230, base - 470 + k * 110, 70, RED)
    elif name == "phone_x":
        p.stick(fx, base, "point", "smile")
        p.phone(px, base - 300, "订阅")
        p.big_x(px, base - 300)
    elif name == "cart":
        p.stick(fx, base, "hold", "smile" if variant == 0 else "sad")
        p.cart(px, base - 40, 7)
        p.text("满300减30", px, 260, 100, RED)
    elif name == "installment":
        p.stick(fx, base, "stand", "sad" if variant else "smile")
        p.calendar(px, base - 330)
        p.text("¥200 × 24期", px, 230, 90, RED)
    elif name == "mood":
        p.stick(fx, base, "sad", "sad")
        for i in range(4):
            p.box(px - 180 + (i % 2) * 180, base - 40 - (i // 2) * 130)
        p.text("...", fx + 90, base - 470, 90)
    elif name == "idea":
        p.stick(fx, base, "up", "smile")
        p.bulb(px, base - 380)
    elif name == "piggy":
        p.stick(fx, base, "hold", "smile")
        p.piggy(px, base - 180)
        p.coin(px, base - 400)
        p.text("20%", px, 220, 120, GREEN)
    elif name == "subscribe":
        p.stick(fx, base, "point", "smile")
        p.rect(px - 260, base - 420, px + 260, base - 260, fill=RED)
        p.text("订阅", px, base - 340, 100, (255, 255, 255))
        p.text("+1", px, base - 160, 90, RED)
    elif name == "broke":
        p.stick(fx, base, "hold", "sad")
        p.rect(px - 160, base - 400, px + 160, base - 200, fill=(230, 230, 230))
        p.text("余额 ¥0", px, base - 300, 70, RED)
    elif name == "leak":
        p.stick(fx, base, "think", "shock")
        for i in range(5):
            p.coin(px - 200 + i * 100, base - 500 + i * 90, 40)
        p.arrow_up(px - 250, base - 560, px + 300, base - 60, RED)
    elif name == "list":
        p.stick(fx, base, "point", "smile")
        for i in range(5):
            p.text(f"{i + 1}. ________", px, 260 + i * 120, 70)
    elif name == "wallet":
        p.stick(fx, base, "hold", "smile")
        p.rect(px - 180, base - 380, px + 180, base - 140, fill=BROWN)
        p.coins(px, base - 420, 3)
    elif name == "snowball":
        p.stick(fx, base, "point", "smile")
        p.snowball(px, base - 220, 120 + 40 * (variant % 2))
    elif name == "clock":
        p.stick(fx, base, "think", "flat")
        p.clock(px, base - 380)
    elif name == "umbrella":
        p.stick(px, base, "up", "smile")
        p.umbrella(px, base - 540)
        p.text("3-6个月生活费", fx, 300, 80, BLUE)
    elif name == "dca":
        p.stick(fx, base, "point", "smile")
        p.calendar(px, base - 330)
        p.coin(px + 110, base - 230, 40)
        p.text("每月自动", px, 230, 90, GREEN)
    elif name == "basket":
        p.stick(fx, base, "hold", "smile")
        p.basket(px, base - 120)
        p.text("分散", px, 300, 100, GREEN)
    elif name == "wave":
        p.stick(fx, base, "stand", "shock" if variant else "flat")
        p.wave(px, base - 380)
        p.text("不构成投资建议", px, 220, 64, RED)
    elif name in ("pie", "need", "want", "save20"):
        hi = {"pie": None, "need": 0, "want": 1, "save20": 2}[name]
        p.stick(fx, base, "point", "smile")
        p.pie(px, base - 380, 220, hi)
        m = re.search(r"(两千五|一千五|一千块)", text)
        if m:
            p.text({"两千五": "¥2500", "一千五": "¥1500", "一千块": "¥1000"}[m.group(1)], fx, 260, 100, RED)
    elif name == "money_big":
        p.stick(fx, base, "up" if variant % 2 == 0 else "hold", "shock")
        for i, n in enumerate([3, 6, 10, 15]):
            p.coins(px - 270 + i * 180, base - 20, n)
        m = re.search(r"([一二三四五六七八九十]+万|百分之四|一千块)", text)
        if m:
            lbl = {"百分之四": "年化 4%", "一千块": "¥1000 / 月"}.get(m.group(1), m.group(1))
            p.text(lbl, px, 220, 120, RED)
    elif name == "compare":
        p.stick(fx, base, "sad", "shock")
        p.compare_bars(px, base - 80, "69万", "37万", 37 / 69)
    elif name == "bookmark":
        p.stick(fx, base, "point", "smile")
        p.d.polygon([(px - 120, base - 560), (px + 120, base - 560), (px + 120, base - 160),
                     (px, base - 260), (px - 120, base - 160)], fill=YELLOW, outline=INK, width=7)
        p.text("收藏", px, base - 420, 80)
    else:
        p.stick(fx, base, "think", "flat")
        p.text("?", fx + 140, base - 520, 200)


def draw_caption(p, text):
    f = ImageFont.truetype(FONT, 54)
    # wrap to ~30 chars per line
    lines = [text[i:i + 30] for i in range(0, len(text), 30)]
    y = H - 60 - 70 * (len(lines) - 1)
    for ln in lines:
        p.d.text((W / 2, y), ln, font=f, fill=INK, anchor="mm", stroke_width=6, stroke_fill="white")
        y += 70


def render_frame(i, text, variant, path, captions=True):
    p = Paint(seed=i * 7919)
    draw_scene(p, scene_for(text), text, variant)
    if captions:
        draw_caption(p, text)
    p.img.save(path)


def thumbnail(title, path):
    p = Paint(seed=42)
    p.d.rectangle([0, 0, W, H], fill=YELLOW)
    p.stick(420, 1000, "up", "shock", 1.6)
    p.coins(1450, 950, 4)
    p.coins(1650, 950, 9)
    p.arrow_up(1700, 640, 1350, 760, RED)
    p.text(title[0], 1150, 260, 170, INK)
    p.text(title[1], 1150, 480, 150, RED)
    p.img.resize((1280, 720)).save(path)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="script.txt (one line per sentence) or an .srt from TurboScribe")
    ap.add_argument("--audio", help="narration audio to mux in (mp3/wav/m4a)")
    ap.add_argument("--out", default="out")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--max-shot", type=float, default=3.0, help="max seconds per image")
    a = ap.parse_args()

    raw = open(a.input, encoding="utf-8").read()
    if a.input.lower().endswith(".srt"):
        cues = parse_srt(raw)
    elif a.audio:
        lines = [l.strip() for l in raw.splitlines() if l.strip() and not l.strip().startswith("#")]
        cues = align_to_audio(lines, a.audio)
    else:
        cues = estimate_from_script(raw)
    shots = split_long(cues, a.max_shot)

    fdir = os.path.join(a.out, "frames")
    shutil.rmtree(fdir, ignore_errors=True)
    os.makedirs(fdir)
    with open(os.path.join(a.out, "timeline.srt"), "w", encoding="utf-8") as f:
        for n, (s, e, t) in enumerate(cues, 1):
            f.write(f"{n}\n{fmt(s)} --> {fmt(e)}\n{t}\n\n")

    concat = []
    prev_end = 0.0
    for i, (s, e, t, v) in enumerate(shots):
        fp = os.path.join(fdir, f"{i:04d}.png")
        render_frame(i, t, v, fp, not a.no_captions)
        start = prev_end if i else 0.0     # cover any gaps between cues
        concat.append(f"file '{os.path.abspath(fp)}'\nduration {e - start:.3f}")
        prev_end = e
    concat.append(f"file '{os.path.abspath(fp)}'")
    lst = os.path.join(a.out, "concat.txt")
    open(lst, "w").write("\n".join(concat) + "\n")
    print(f"{len(shots)} images rendered for {len(cues)} lines, {prev_end:.1f}s")

    out_mp4 = os.path.join(a.out, "video.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst]
    if a.audio:
        cmd += ["-i", a.audio, "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20", out_mp4]
    subprocess.run(cmd, check=True)
    print("video:", out_mp4)

    m = re.search(r"^# thumb:\s*(.+?)\|(.+)$", raw, re.M)
    thumbnail((m.group(1).strip(), m.group(2).strip()) if m else ("存不下钱？", "5个隐形陷阱"),
              os.path.join(a.out, "thumbnail.png"))
    chapters = [(int(n), t.strip()) for n, t in re.findall(r"^# chapter:\s*(\d+)\s+(.+)$", raw, re.M)]
    if chapters:
        with open(os.path.join(a.out, "chapters.txt"), "w", encoding="utf-8") as f:
            for n, t in chapters:
                sec = int(cues[n - 1][0]) if n > 1 else 0
                f.write(f"{sec // 60}:{sec % 60:02d} {t}\n")
        print("chapters:", os.path.join(a.out, "chapters.txt"))
    print("thumbnail:", os.path.join(a.out, "thumbnail.png"))


if __name__ == "__main__":
    main()
