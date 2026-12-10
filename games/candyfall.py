"""Candy Fall: matcha godisar innan tiden rinner ut! Tryck intilliggande rutor for att byta.
3+ i rad = borta + tid. 4 = radrensare. 5+ = bomb. Specialer = MASSIV tid!"""
import math
from PIL import Image, ImageDraw, ImageFilter, ImageChops
from dashpanel import gamesdk as sdk

META = {
    'api': 1,
    'id': 'candyfall',
    'name': 'Candy Fall',
    'desc': 'Matcha godisar innan tiden rinner ut! 3+ = tid, specialer = MASSIV tid!',
    'version': 2,
}

# --- brade (centrerat) ---
COLS, ROWS = 8, 7
CELL = 60
PAD = 16
BOARD_W = COLS * CELL            # 480
BOARD_H = ROWS * CELL            # 420
BX = (1024 - BOARD_W) // 2       # 272 centrerat
BY = 140
BOARD = (BX - 6, BY - 6, BX + BOARD_W + 6, BY + BOARD_H + 6)

# --- HUD (inget overlappar nagonting annat) ---
HUD_TOP = (PAD, 86, 1024 - PAD, 110)
TIME_BAR = (PAD, 112, 1024 - PAD, 134)
TIME_BAR_BG = (PAD + 4, 116, 1024 - PAD - 4, 130)
RESTART = (896, 86, 1008, 110)

# --- debugruta ---
DEBUG = (PAD, 570, 1024 - PAD, 596)

# --- overlay / start-knapp (centrerad) ---
OVERLAY = (262, 160, 762, 440)
START = (380, 340, 644, 400)

# --- farger ---
CANDY = [
    (239, 68, 68),    # 0 rod
    (59, 130, 246),   # 1 bla
    (34, 197, 94),    # 2 groen
    (250, 204, 21),   # 3 gul
    (168, 85, 247),   # 4 lila
    (251, 146, 60),   # 5 orange
]

# --- tid (1 sekund = 100 enheter) ---
INIT_TIME = 2000     # starta med 20s
TIME_3 = 100         # 3-match = +1s
TIME_4 = 200         # 4-match = +2s
TIME_5 = 300         # 5-match = +3s
TIME_SPECIAL = 500   # extramatchning (special aktiveras) = +5s
MAX_TIME = 2000      # tid kan inte overstiga startiden

# --- animation (SEKUNDER - loop.time() ar i sekunder!) ---
FALL_DURATION = 0.26
FADE_DURATION = 0.16


def _candy_color(t):
    if isinstance(t, int) and 0 <= t < len(CANDY):
        return CANDY[t]
    return CANDY[0]


# special-kodning: varde = 1000 + kind*100 + farg (kind 0=rad 1=kolumn 2=bomb 3=inslagen)
SPEC_BASE = 1000


def _is_special(t):
    return isinstance(t, int) and t >= SPEC_BASE


def _spec_kind(t):
    return (t // 100) % 10


def _color_of(t):
    return t % 100 if _is_special(t) else t


def _make_special(kind, color):
    return SPEC_BASE + kind * 100 + color


def _color_at(board, cell):
    return _color_of(board[cell[0]][cell[1]])


def _is_clearable(t):
    return t >= 0


# --- ikoner inbaddade i filen (genereras med PIL, ingen PNG-asset) ---
ICON_SIZE = 52
_icon_cache = {}


def _icon_mask(name):
    m = _icon_cache.get(name)
    if m is None:
        S = ICON_SIZE
        im = Image.new('L', (S, S), 0)
        d = ImageDraw.Draw(im)
        if name == 'cf_heart':
            d.ellipse((6, 8, 28, 30), 255)
            d.ellipse((24, 8, 46, 30), 255)
            d.polygon([(7, 24), (45, 24), (26, 48)], 255)
        elif name == 'cf_star':
            pts = []
            for i in range(10):
                rad = 24 if i % 2 == 0 else 10
                a = math.pi / 2 + i * math.pi / 5
                pts.append((26 + rad * math.cos(a), 26 - rad * math.sin(a)))
            d.polygon(pts, 255)
        elif name == 'cf_drop':
            d.polygon([(26, 4), (40, 26), (12, 26)], 255)
            d.ellipse((10, 22, 42, 48), 255)
        elif name == 'cf_diamond':
            d.polygon([(26, 3), (47, 26), (26, 49), (5, 26)], 255)
        elif name == 'cf_flower':
            for i in range(6):
                a = i * math.pi / 3
                x = 26 + 14 * math.cos(a)
                y = 26 + 14 * math.sin(a)
                d.ellipse((x - 10, y - 10, x + 10, y + 10), 255)
            d.ellipse((18, 18, 34, 34), 255)
        elif name == 'cf_candy':
            d.ellipse((14, 14, 38, 38), 255)
            d.polygon([(16, 16), (2, 6), (2, 26)], 255)
            d.polygon([(36, 16), (50, 6), (50, 26)], 255)
        m = im
        _icon_cache[name] = m
    return m


def _shade(col, f):
    """f >1 = mot vitt, f <1 = morknare."""
    if f >= 1:
        k = f - 1
        return tuple(int(c + (255 - c) * k) for c in col)
    return tuple(int(c * f) for c in col)


_icon_img_cache = {}


def _icon_image(ci):
    """For-an en godis i fargindex ci: (rgb, alpha) med kontur + gradient + blank."""
    if ci in _icon_img_cache:
        return _icon_img_cache[ci]
    name = {0: 'cf_heart', 1: 'cf_star', 2: 'cf_drop', 3: 'cf_diamond', 4: 'cf_flower', 5: 'cf_candy'}[ci]
    col = CANDY[ci]
    S = ICON_SIZE
    mask = _icon_mask(name)
    alpha = mask.filter(ImageFilter.MaxFilter(5))          # utokad for kontur
    rgb = Image.new('RGB', (S, S), (0, 0, 0))
    rgb.paste(_shade(col, 0.45), (0, 0), alpha)            # mork kant
    grad = Image.new('RGB', (S, S))                        # gradient kropp
    px = grad.load()
    top = _shade(col, 1.35)
    bot = _shade(col, 0.65)
    for y in range(S):
        f = y / (S - 1)
        c = tuple(int(top[i] + (bot[i] - top[i]) * f) for i in range(3))
        for x in range(S):
            px[x, y] = c
    rgb.paste(grad, (0, 0), mask)
    hl = Image.new('L', (S, S), 0)                         # blank highlights uppe till venster
    hd = ImageDraw.Draw(hl)
    hd.ellipse((10, 6, 30, 24), 150)
    hl = ImageChops.multiply(hl.filter(ImageFilter.GaussianBlur(3)), mask)
    rgb.paste(_shade(col, 1.9), (0, 0), hl)
    _icon_img_cache[ci] = (rgb, alpha)
    return _icon_img_cache[ci]


def _draw_candy(img, cx, cy, t, size):
    """Bas-godis = for-an ikon i sin färg. Specialer visar riktning/effekt tydligt."""
    if _is_special(t):
        kind = _spec_kind(t)
        ci = _color_of(t)
        if kind == 2:   # fargbomb: mork sfar med regnbagsprickar (tar en farg)
            sdk.circle(img, cx - 18, cy - 18, 36, (25, 25, 30))
            sdk.circle(img, cx - 15, cy - 15, 30, (60, 60, 70))
            for i, cc2 in enumerate(CANDY):
                a = math.pi / 2 + i * math.pi / 3
                x = int(cx + 9 * math.cos(a))
                y = int(cy - 9 * math.sin(a))
                sdk.circle(img, x - 4, y - 4, 8, cc2)
            return
        rgb, alpha = _icon_image(ci)
        img.paste(rgb, (cx - ICON_SIZE // 2, cy - ICON_SIZE // 2), alpha)
        w = (255, 255, 255)
        if kind == 0:   # rensar horisontellt: vatterga rander
            for dy in (-8, 0, 8):
                sdk.rbox(img, cx - 18, cy + dy - 2, cx + 18, cy + dy + 2, 2, w)
        elif kind == 1:  # rensar vertikalt: lodrata rander
            for dx in (-8, 0, 8):
                sdk.rbox(img, cx + dx - 2, cy - 18, cx + dx + 2, cy + 18, 2, w)
        elif kind == 3:  # inslagen: exploderar - vit ring + spetsar
            sdk.circle(img, cx - 20, cy - 20, 40, w)
            sdk.circle(img, cx - 16, cy - 16, 32, (250, 204, 21))
            for dx, dy in ((-16, -16), (10, -16), (-16, 10), (10, 10)):
                sdk.rbox(img, cx + dx, cy + dy, cx + dx + 6, cy + dy + 6, 2, w)
        return

    # bas-godisar: for-an ikon (kontur+gradient+blank), centrerad i cellen
    if 0 <= t < 6:
        rgb, alpha = _icon_image(t)
        img.paste(rgb, (cx - ICON_SIZE // 2, cy - ICON_SIZE // 2), alpha)


def _cell_rect(r, c):
    return (BX + c * CELL, BY + r * CELL, BX + (c + 1) * CELL, BY + (r + 1) * CELL)


def _cell_center(r, c):
    return (BX + c * CELL + CELL // 2, BY + r * CELL + CELL // 2)


class Game(sdk.GameBase):
    def setup(self):
        self.best = 0
        self.board = [[-1] * COLS for _ in range(ROWS)]
        self.selected = None
        self.processing = False
        self.running = False
        self.score = 0
        self.time_left = INIT_TIME
        self.game_over = False
        self._timer_active = False
        self._fade_out = {}    # {(r,c): (start_time, type)}
        self._falling = {}     # {(r,c): (start_r, start_time)}
        self._last = ''        # debug: senaste handning
        self._drag = None      # (r,c) var trycket borjade
        self._drag_to = None   # (r,c) var fingret ar nu
        self._act_color = None # bomb-manal farg (None = slump)

    # ---- sparfil ----
    def state(self):
        return {
            'best': self.best, 'score': self.score, 'time_left': self.time_left,
            'board': self.board, 'running': self.running, 'game_over': self.game_over,
        }

    def restore(self, d):
        self.best = max(0, int(d.get('best', 0)))
        self.score = max(0, int(d.get('score', 0)))
        self.time_left = max(0, int(d.get('time_left', INIT_TIME)))
        b = d.get('board', [])
        if isinstance(b, list) and len(b) == ROWS and all(
                isinstance(row, list) and len(row) == COLS for row in b):
            self.board = [[int(v) for v in row] for row in b]
        else:
            self.board = [[-1] * COLS for _ in range(ROWS)]
        self.running = bool(d.get('running', False))
        self.game_over = bool(d.get('game_over', False))

    # ---- input ----
    def on_open(self):
        if self.running and not self.game_over:
            # Starta om timern - annars fryser tiden efter ateroppning!
            self._start_timer()
            # Los ev. matches som lagts i sparfilen sa att inget matchbart ligger kvar.
            if self._find_matches():
                self._start_anim()

    def on_close(self):
        self.cancel('timer')
        self.cancel('anim')
        self._timer_active = False
        self.processing = False
        self.selected = None

    def targets(self):
        if not self.running or self.game_over:
            return [('start', OVERLAY)]
        return [('restart', RESTART)]

    def on_tap(self, name):
        if name == 'start':
            if self.game_over or not self.running:
                self._new_game()
            self.save_soon()
            self.invalidate()
            return
        if name == 'restart':
            if self.running and not self.game_over:
                self._new_game()
                self.save_soon()
                self.invalidate()
            return

    def _cell_at(self, x, y):
        r = (y - BY) // CELL
        c = (x - BX) // CELL
        if 0 <= r < ROWS and 0 <= c < COLS and _is_clearable(self.board[r][c]):
            return (r, c)
        return None

    def on_down(self, x, y):
        try:
            if self.processing or not self.running or self.game_over:
                self._last = 'block(proc=%s run=%s over=%s)' % (self.processing, self.running, self.game_over)
                return
            cell = self._cell_at(x, y)
            if cell is None:
                self._last = 'miss(%s,%s)' % (x, y)
                return
            r, c = cell
            # tap-tap: om en godis ar vald och detta ar granne -> byta direkt
            if self.selected is not None and self.selected != (r, c) \
                    and abs(r - self.selected[0]) + abs(c - self.selected[1]) == 1:
                sr, sc = self.selected
                self.selected = None
                self._drag = None
                self._swap_cells(sr, sc, r, c)
                return
            self._drag = (r, c)
            self.selected = (r, c)
            self.invalidate(_cell_rect(r, c))
            self._last = 'tryck/drag fran (%s,%s)' % (r, c)
        except Exception as e:
            self.log('KRASH on_down: %s' % e)

    def on_move(self, x, y):
        try:
            if self._drag is None or self.processing:
                return
            cell = self._cell_at(x, y)
            if cell is None:
                return
            if cell != self._drag_to:
                self._drag_to = cell
                self.invalidate(_cell_rect(cell[0], cell[1]))
            # Byt direkt nar fingret far en granne (kraver inte pa litlig "up")
            sr, sc = self._drag
            if cell != (sr, sc) and abs(cell[0] - sr) + abs(cell[1] - sc) == 1:
                self._drag = None
                self._drag_to = None
                self.selected = None
                self._swap_cells(sr, sc, cell[0], cell[1])
        except Exception as e:
            self.log('KRASH on_move: %s' % e)

    def on_up(self, x, y):
        try:
            start = self._drag
            self._drag = None
            self._drag_to = None
            if start is None:
                return
            cell = self._cell_at(x, y)
            if cell is None:
                self.selected = None
                self.invalidate()
                return
            r, c = cell
            if cell == start:
                if _is_special(self.board[r][c]):
                    self.selected = None
                    self._activate_special(r, c)   # tryck på special = detonera
                return   # annars rent tryck: behall markeringen
            if abs(r - start[0]) + abs(c - start[1]) == 1:
                self.selected = None
                self._swap_cells(start[0], start[1], r, c)
            else:
                self.selected = (r, c)
                self.invalidate()
        except Exception as e:
            self.log('KRASH on_up: %s' % e)

    # ---- nytt spel ----
    def _new_game(self):
        self.cancel('timer')
        self.cancel('anim')
        self.running = True
        self.game_over = False
        self.score = 0
        self.time_left = INIT_TIME
        self.processing = False
        self.selected = None
        self._fade_out.clear()
        self._falling.clear()
        self._fill_board()
        self._start_timer()

    def _fill_board(self):
        while True:
            self.board = [[self.rng.randrange(0, 6) for _ in range(COLS)] for _ in range(ROWS)]
            if not self._find_matches():
                break

    # ---- tid ----
    def _start_timer(self):
        self.cancel('timer')
        self._timer_active = True
        self._tick_timer()

    def _tick_timer(self):
        if not self._timer_active:
            return
        self.time_left -= 20
        if self.time_left <= 0:
            self.time_left = 0
            self._game_over()
            return
        # Sakkerhetsnat: los ev. matches i vilo (t.ex. fran sparfil)
        if not self.processing and self._find_matches():
            self._start_anim()
        self.invalidate(TIME_BAR)
        self.invalidate(HUD_TOP)
        self.later('timer', 0.2, self._tick_timer)

    def _game_over(self):
        self.running = False
        self.game_over = True
        self._timer_active = False
        self.cancel('timer')
        if self.score > self.best:
            self.best = self.score
            self.save_now(force=True)
        else:
            self.save_soon()
        self.invalidate()

    # ---- swap & match ----
    def _swap_cells(self, r1, c1, r2, c2):
        try:
            a = self.board[r1][c1]
            b = self.board[r2][c2]
            self.board[r1][c1], self.board[r2][c2] = b, a
            if self._find_matches():
                self._last = 'swap(%s,%s-%s,%s) OK' % (r1, c1, r2, c2)
                self._start_anim()
                return
            # bomb byst: rensa partnerns farg
            if _is_special(a) and _spec_kind(a) == 2:
                self._last = 'bomb byts(%s)' % _color_of(b)
                self._activate_special(r2, c2, _color_of(b))
                return
            if _is_special(b) and _spec_kind(b) == 2:
                self._last = 'bomb byts(%s)' % _color_of(a)
                self._activate_special(r1, c1, _color_of(a))
                return
            if _is_special(a) or _is_special(b):
                self._last = 'special flyttad'   # behall bytet, special kan placeras
                self.invalidate(sdk.union(_cell_rect(r1, c1), _cell_rect(r2, c2)))
                return
            self.board[r1][c1], self.board[r2][c2] = b, a
            self._last = 'swap revert'
            self.invalidate(sdk.union(_cell_rect(r1, c1), _cell_rect(r2, c2)))
        except Exception as e:
            self.log('KRASH _swap_cells: %s' % e)

    def _start_anim(self):
        self.processing = True
        self._anim_tick()

    def _anim_tick(self):
        if not self.processing:
            return
        try:
            now = self.loop.time()
            self._fade_out = {k: v for k, v in self._fade_out.items() if now - v[0] < FADE_DURATION}
            self._falling = {k: v for k, v in self._falling.items() if now - v[1] < FALL_DURATION}
            self.invalidate(BOARD)
            matches = self._find_matches()
            if matches and not self._falling and not self._fade_out:
                self._do_clear(matches)
            if self._falling or self._fade_out or matches:
                self.later('anim', 0.05, self._anim_tick)
            else:
                self.processing = False
                self.save_soon()
                self.invalidate()
        except Exception as e:
            self.log('KRASH anim: %s' % e)
            self.processing = False
            self.invalidate()

    def _do_clear(self, matches):
        plan = self._plan_specials(matches)      # {(r,c): specialstyp} som lever kvar
        cleared = set()
        for cells in matches:
            for cell in cells:
                cleared.add(cell)
        for cell in plan:
            cleared.discard(cell)                # special-cellen overlever
        time_gain = 0
        for cells in matches:
            sz = len(cells)
            time_gain += TIME_5 if sz >= 5 else TIME_4 if sz == 4 else TIME_3
        self._resolve(cleared, plan, time_gain)

    def _plan_specials(self, matches):
        """Bestom vilka celler som blir specialer: 5+ = bomb, L/T = inslagen, 4 = randig."""
        runs = []
        for cells in matches:
            horiz = cells[0][0] == cells[-1][0]
            runs.append([horiz, cells, False])
        plan = {}
        for run in runs:                          # 5 i rad -> fargbomb
            horiz, cells, used = run
            if len(cells) >= 5:
                r, c = cells[len(cells) // 2]
                plan[(r, c)] = _make_special(2, _color_at(self.board, cells[0]))
                run[2] = True
        for i in range(len(runs)):                # korsande rader (L/T) -> inslagen
            for j in range(i + 1, len(runs)):
                hi, ci, ui = runs[i]
                hj, cj, uj = runs[j]
                if hi == hj:
                    continue
                inter = set(ci) & set(cj)
                if inter and (min(len(ci), len(cj)) >= 3):
                    r, c = sorted(inter)[0]
                    if (r, c) not in plan:
                        plan[(r, c)] = _make_special(3, _color_at(self.board, ci[0]))
                        runs[i][2] = True
                        runs[j][2] = True
        for run in runs:                          # 4 i rad -> randig (rad/kolumn)
            horiz, cells, used = run
            if len(cells) == 4 and not used:
                r, c = cells[len(cells) // 2]
                plan[(r, c)] = _make_special(0 if horiz else 1, _color_at(self.board, cells[0]))
                run[2] = True
        return plan

    def _expand_special(self, mr, mc, cleared):
        kind = _spec_kind(self.board[mr][mc])
        added = False
        if kind == 0:                             # rensar rad
            for cc in range(COLS):
                if (mr, cc) not in cleared:
                    cleared.add((mr, cc)); added = True
        elif kind == 1:                           # rensar kolumn
            for rr in range(ROWS):
                if (rr, mc) not in cleared:
                    cleared.add((rr, mc)); added = True
        elif kind == 2:                           # bomb: rensa en farg
            color = self._act_color if self._act_color is not None else _color_of(self.board[mr][mc])
            for rr in range(ROWS):
                for cc in range(COLS):
                    if _color_of(self.board[rr][cc]) == color and (rr, cc) not in cleared:
                        cleared.add((rr, cc)); added = True
        elif kind == 3:                           # inslagen: 3x3
            for dr in range(-1, 2):
                for dc in range(-1, 2):
                    nr, nc = mr + dr, mc + dc
                    if 0 <= nr < ROWS and 0 <= nc < COLS and (nr, nc) not in cleared:
                        cleared.add((nr, nc)); added = True
        return added

    def _resolve(self, cleared, persist, time_gain):
        destroyed_special = any(_is_special(self.board[r][c]) for (r, c) in cleared)
        changed = True
        while changed:
            changed = False
            for (mr, mc) in list(cleared):
                if _is_special(self.board[mr][mc]):
                    if self._expand_special(mr, mc, cleared):
                        changed = True
        points = len(cleared) * 10
        if destroyed_special:
            time_gain += TIME_SPECIAL
        self.time_left = min(self.time_left + time_gain, MAX_TIME)
        self.score += points

        now = self.loop.time()
        for (mr, mc) in cleared:
            self._fade_out[(mr, mc)] = (now, self.board[mr][mc])
            self.board[mr][mc] = -1
        for (r, c), ty in persist.items():
            self.board[r][c] = ty
        self._apply_gravity_anim(now)
        self._fill_gaps_anim(now)
        self.invalidate(BOARD); self.invalidate(HUD_TOP); self.invalidate(TIME_BAR)

    def _activate_special(self, r, c, color=None):
        if _is_special(self.board[r][c]):
            self._act_color = color
            try:
                self._resolve({(r, c)}, {}, TIME_SPECIAL)
            finally:
                self._act_color = None

    def _apply_gravity_anim(self, now):
        for c in range(COLS):
            write = ROWS - 1
            for r in range(ROWS - 1, -1, -1):
                if self.board[r][c] >= 0:
                    if write != r:
                        self._falling[(write, c)] = (r, now)
                    self.board[write][c] = self.board[r][c]
                    write -= 1
            for r in range(write, -1, -1):
                self.board[r][c] = -1

    def _fill_gaps_anim(self, now):
        for c in range(COLS):
            n = 0
            for r in range(ROWS - 1, -1, -1):
                if self.board[r][c] < 0:
                    self.board[r][c] = self.rng.randrange(0, 6)
                    self._falling[(r, c)] = (-1 - n, now)
                    n += 1

    # ---- match-detektion ----
    def _find_matches(self, board=None):
        if board is None:
            board = self.board
        matches = []
        for r in range(ROWS):
            count = 1
            for c in range(1, COLS):
                if _is_clearable(board[r][c]) and _color_of(board[r][c]) == _color_of(board[r][c - 1]):
                    count += 1
                else:
                    if count >= 3:
                        matches.append([(r, c - count + i) for i in range(count)])
                    count = 1
            if count >= 3:
                matches.append([(r, COLS - count + i) for i in range(count)])
        for c in range(COLS):
            count = 1
            for r in range(1, ROWS):
                if _is_clearable(board[r][c]) and _color_of(board[r][c]) == _color_of(board[r - 1][c]):
                    count += 1
                else:
                    if count >= 3:
                        matches.append([(r - count + i, c) for i in range(count)])
                    count = 1
            if count >= 3:
                matches.append([(ROWS - count + i, c) for i in range(count)])
        return matches

    # ---- ritning ----
    def paint(self, img, rect):
        if sdk.meets(rect, HUD_TOP):
            sdk.fill(img, HUD_TOP, sdk.CARD)
            sdk.text(img, PAD + 4, 104, 'Poang %d' % self.score, 400, 20, sdk.TEXT)
            sdk.centered(img, 512, 104, 'Rekord %d' % self.best, 400, 18, sdk.MUTED)

        if sdk.meets(rect, TIME_BAR):
            sdk.fill(img, TIME_BAR, sdk.CARD)
            sdk.fill(img, TIME_BAR_BG, (40, 40, 40))
            pct = max(0.0, min(1.0, self.time_left / INIT_TIME))
            fill_w = int((TIME_BAR_BG[2] - TIME_BAR_BG[0]) * pct)
            col = sdk.RED if self.time_left < 500 else sdk.WARN if self.time_left < 1000 else sdk.GREEN
            sdk.fill(img, (TIME_BAR_BG[0], TIME_BAR_BG[1], TIME_BAR_BG[0] + fill_w, TIME_BAR_BG[3]), col)
            sdk.text(img, TIME_BAR_BG[0] + 4, TIME_BAR_BG[1] + 11, 'Tid', 400, 13, sdk.TEXT)
            sdk.text(img, TIME_BAR_BG[2] - 4, TIME_BAR_BG[1] + 11, '%.1f s' % (self.time_left / 100), 400, 13, sdk.TEXT, anchor='rs')

        if sdk.meets(rect, RESTART):
            sdk.button(img, RESTART, 'Om', 'normal', self.pressed == 'restart', size=18)

        if sdk.meets(rect, BOARD):
            sdk.fill(img, sdk.clip(rect, BOARD), sdk.CARD)
            now = self.loop.time()
            for r in range(ROWS):
                for c in range(COLS):
                    t = self.board[r][c]
                    cx, cy = _cell_center(r, c)
                    is_fading = (r, c) in self._fade_out
                    is_falling = (r, c) in self._falling
                    if not _is_clearable(t) and not is_fading and not is_falling:
                        continue
                    if self.selected == (r, c) and not is_fading:
                        sdk.fill(img, (BX + c * CELL, BY + r * CELL, BX + (c + 1) * CELL, BY + (r + 1) * CELL), (60, 60, 80))
                    if is_fading:
                        st, ct = self._fade_out[(r, c)]
                        if now - st < FADE_DURATION:
                            _draw_candy(img, cx, cy, ct, CELL - 8)
                            continue
                        del self._fade_out[(r, c)]
                    if is_falling:
                        start_r, st = self._falling[(r, c)]
                        if now - st < FALL_DURATION:
                            p = (now - st) / FALL_DURATION
                            ease = 1 - (1 - p) ** 3
                            sy = BY + start_r * CELL + CELL // 2
                            ey = cy
                            dy = int(sy + (ey - sy) * ease)   # PIL kraver heltal!
                            rr = (CELL - 8) // 2
                            dy = max(dy, BY + rr)   # ritar aldrig over HUD
                            _draw_candy(img, cx, dy, t, CELL - 8)
                            continue
                        del self._falling[(r, c)]
                    _draw_candy(img, cx, cy, t, CELL - 8)

        if sdk.meets(rect, DEBUG):
            sdk.fill(img, DEBUG, (20, 20, 30))
            msg = '%s | proc=%s fall=%d fade=%d match=%d | sel=%s' % (
                self._last, self.processing, len(self._falling), len(self._fade_out),
                len(self._find_matches()), self.selected)
            sdk.text(img, PAD + 4, 588, msg, 400, 12, (120, 255, 120))

        if not self.running or self.game_over:
            if sdk.meets(rect, OVERLAY):
                sdk.fill(img, sdk.clip(rect, OVERLAY), sdk.BG)
                sdk.rbox(img, OVERLAY[0], OVERLAY[1], OVERLAY[2], OVERLAY[3], 24, sdk.CARD)
                sdk.bbox(img, OVERLAY[0], OVERLAY[1], OVERLAY[2], OVERLAY[3], 24, sdk.CARD, sdk.CARD_BORDER, 2)
                if self.game_over:
                    sdk.centered(img, 512, 210, 'Slut!', 500, 40, sdk.RED)
                    sdk.centered(img, 512, 260, 'Poang: %d' % self.score, 400, 28, sdk.TEXT)
                    if self.score >= self.best:
                        sdk.centered(img, 512, 300, 'Nytt rekord!', 500, 24, sdk.GREEN)
                else:
                    sdk.centered(img, 512, 210, 'Candy Fall', 500, 36, sdk.BLUE_L)
                    sdk.centered(img, 512, 255, 'Matcha 3+ godisar', 400, 22, sdk.MUTED)
                    sdk.centered(img, 512, 285, 'for att fa tid!', 400, 22, sdk.MUTED)
                sdk.button(img, START, 'Start', 'primary', self.pressed == 'start', size=28)


def draw_icon(im):
    sdk.circle(im, 16, 16, 50, CANDY[0])
    sdk.circle(im, 72, 16, 50, CANDY[1])
    sdk.circle(im, 16, 72, 50, CANDY[2])
    sdk.circle(im, 72, 72, 50, CANDY[3])
    sdk.circle(im, 44, 44, 50, CANDY[4])


def status(data):
    if not data:
        return None
    if data.get('game_over') or not data.get('running'):
        best = data.get('best', 0)
        if best:
            return 'Rekord %d' % best, False
    if data.get('running') and not data.get('game_over'):
        return 'Pagaende · %d' % data.get('score', 0), True
    return None