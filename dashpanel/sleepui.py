"""Skärmens vila på inställningssidan: samma val som på redigeringssidan (screen i konfigurationen). Dimma på/av och vilken flik
som visas i dimmat läge är varsin knapp bredvid reglagen. Tiden då skärmen släcks helt är ett eget reglage över dygnet, från
klockan 12 till klockan 12 så att natten hamnar i mitten, med en kula för start och en för slut och på/av till höger. Finns fler
släcktider (från redigeringssidan) gäller reglaget den första och de andra syns i spåret. Här finns måtten, vad ett tryck
träffar, ändringarna och ritningen; ui.py sköter resten."""
import copy

from . import theme as T
from .config import minutes
from .gfx import bbox, blend, circle, fit, icon, rbox, snap, text, text_width
from .views import SLIDER_ROWS, clear, draw_toggle

TIME_Y = 466                                # tidsradens överkant
TIME_RECT = (36, TIME_Y + 4, 884, TIME_Y + 88)      # det som ritas om när en tid ändras
TIME_HIT = (24, TIME_Y + 38, 880, TIME_Y + 92)
TRACK = (52, 868)
CX0, CX1 = 70, 850                          # klockan 12 till vänster och till höger
VALUE_X = 878
NOON, DAY, STEP = 720, 1440, 30             # minuter: reglaget börjar klockan 12 och går i halvtimmar
N = DAY // STEP
SET_BTN = {('dim',): (752, SLIDER_ROWS[0] + 11, 992, SLIDER_ROWS[0] + 75),      # till höger om ljusstyrkan
           ('tab',): (752, SLIDER_ROWS[1] + 11, 992, SLIDER_ROWS[1] + 75),      # till höger om tiden
           ('times',): (892, TIME_Y + 12, 992, TIME_Y + 80)}                    # till höger om släcktiden
SAME_PAGE = 'Sidan som visas'
DISABLED = (84, 84, 84)
NEW_TIME = {'from': '22:00', 'to': '06:00'}


# ---------------------------------------------------------------- ändringar (ger en ny screen-dict, rör inte den gamla)
def next_tab(cur, tabs):
    """Nästa val för fliken i dimmat läge: sidan som visas, sedan flikarna i ordning och runt igen."""
    ids = [''] + [t['id'] for t in tabs]
    return ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ''


def times_on(screen):
    """Släcks skärmen helt under någon tid (i stället för att dimmas)?"""
    return screen['idle'] == 'dim' and screen['off_on'] and bool(screen['off_times'])


def change(screen, name, tabs):
    """Ett tryck på knappen name -> ny screen."""
    s = copy.deepcopy(screen)
    if name == ('dim',):
        s['idle'] = 'off' if s['idle'] == 'dim' else 'dim'
    elif name == ('tab',):
        s['idle_tab'] = next_tab(s['idle_tab'], tabs)
    elif name == ('times',):
        s['off_on'] = not times_on(s)           # av: tiderna är kvar till nästa gång
        if s['off_on'] and not s['off_times']:
            s['off_times'].append(dict(NEW_TIME))
    return s


def pos(t, end):
    """Var på reglaget en tid ligger, i steg från klockan 12 (0-48, inte jämnt om tiden inte är det)."""
    m = (minutes(t[end]) - NOON) % DAY
    return (DAY if end == 'to' and m == 0 else m) / float(STEP)


def cx(p):
    return snap(CX0 + (CX1 - CX0) * p / float(N))


def knob_at(x, t):
    """Kulan närmast x: 'from' eller 'to'."""
    return 'from' if abs(x - cx(pos(t, 'from'))) < abs(x - cx(pos(t, 'to'))) else 'to'


def drag(screen, end, x):
    """Kulan end (from/to) på den första släcktiden dras till x -> ny screen. Kulorna går inte förbi varandra."""
    s = copy.deepcopy(screen)
    t = s['off_times'][0]
    a, b = pos(t, 'from'), pos(t, 'to')
    i = int(round((x - CX0) * N / float(CX1 - CX0)))
    if a < b:
        lo, hi = (1 if b == N else 0, -int(-b // 1) - 1) if end == 'from' else (int(a) + 1, N - 1 if a == 0 else N)
    else:                                       # tiden går över klockan 12: från höger kant in från vänster
        lo, hi = (int(b) + 1, N - 1) if end == 'from' else (1, -int(-a // 1) - 1)
    if lo <= hi:
        t[end] = '%02d:%02d' % divmod((max(lo, min(hi, i)) * STEP + NOON) % DAY, 60)
    return s


def targets(screen):
    """Knapparna bredvid reglagen: [(namn, ruta)]. Fliken och släcktiden går bara att välja när skärmen dimmas."""
    return [(n, r) for n, r in SET_BTN.items() if n == ('dim',) or screen['idle'] == 'dim']


# ---------------------------------------------------------------- ritning
def _box(img, r, pressed):
    clear(img, *r, color=T.CARD)
    bbox(img, r[0], r[1], r[2], r[3], 16, blend(T.BTN_BG, (255, 255, 255), 0.09) if pressed else T.BTN_BG, T.CARD_BORDER, 2)


def _time_row(img, times, on, active):
    """Reglaget för släcktiden. on: gäller den? active: kulan under fingret (from/to) eller None."""
    clear(img, *TIME_RECT, color=T.CARD)
    col = T.TEXT if on else DISABLED
    icon(img, 'MonitorOff', 28, 40, TIME_Y + 12, T.MUTED if on else DISABLED)
    text(img, 80, TIME_Y + 33, 'Släck helt', 500, 21, col)
    if on and len(times) > 1:
        text(img, 80 + text_width('Släck helt', 500, 21) + 14, TIME_Y + 33, '+%d till på webbsidan' % (len(times) - 1), 400, 16, T.MUTED)
    t = times[0] if times else NEW_TIME
    if on:
        x = VALUE_X
        for end, label in (('to', 'Till'), ('from', 'Från')):
            text(img, x, TIME_Y + 33, t[end], 500, 24, T.BLUE_L if active == end else T.TEXT, anchor='rs')
            x -= text_width(t[end], 500, 24) + 10
            text(img, x, TIME_Y + 33, label, 400, 18, T.MUTED, anchor='rs')
            x -= text_width(label, 400, 18) + 34
    else:
        text(img, VALUE_X, TIME_Y + 33, 'Av', 500, 24, DISABLED, anchor='rs')
    cy = TIME_Y + 56
    rbox(img, TRACK[0], cy - 6, TRACK[1], cy + 6, 6, T.SLIDER_EMPTY)
    if on:
        for k in range(len(times) - 1, -1, -1):         # den första överst
            a, b, fill = cx(pos(times[k], 'from')), cx(pos(times[k], 'to')), T.BLUE if k == 0 else T.BLUE_D
            for x0, x1 in ((a, b),) if a < b else ((a, TRACK[1]), (TRACK[0], b)):
                rbox(img, x0, cy - 6, max(x1, x0 + 12), cy + 6, 6, fill)
    for p in range(0, N + 1, 6):
        s = '%02d' % ((p // 2 + 12) % 24)
        text(img, cx(p) - text_width(s, 400, 13) / 2.0, TIME_Y + 86, s, 400, 13, T.FOOT if on else DISABLED)
    for end in ('from', 'to') if active != 'from' else ('to', 'from'):      # kulan under fingret överst
        r = 18 if active == end else 16
        circle(img, cx(pos(t, end)) - r, cy - r, 2 * r, T.BLUE_L if active == end else col)


def draw(img, put, screen, tabs, pressed, active):
    """Ritar valen. put(id, nyckel, ruta, funktion) ritar bara om det som ändrats; pressed: knappen som trycks, active: kulan på
    släcktiden som dras."""
    dim, on, times = screen['idle'] == 'dim', times_on(screen), screen['off_times']
    title = next((t['title'] for t in tabs if t['id'] == screen['idle_tab']), SAME_PAGE)
    r1, r2, r3 = SET_BTN[('dim',)], SET_BTN[('tab',)], SET_BTN[('times',)]
    p1, p2 = pressed == ('dim',), pressed == ('tab',)

    def mode():
        _box(img, r1, p1)
        text(img, r1[0] + 18, (r1[1] + r1[3]) // 2 + 7, 'Dimma ner', 500, 20, T.TEXT)
        draw_toggle(img, r1[2] - 98, (r1[1] + r1[3]) // 2 - 24, dim)
    put('setdim', (dim, p1), r1, mode)

    def tab():
        _box(img, r2, p2)
        text(img, r2[0] + 18, r2[1] + 26, 'Visa när dimmad', 400, 15, T.MUTED if dim else DISABLED)
        text(img, r2[0] + 18, r2[1] + 50, fit(title, 500, 20, r2[2] - r2[0] - 64), 500, 20, T.TEXT if dim else DISABLED)
        icon(img, 'ChevronRight', 28, r2[2] - 38, (r2[1] + r2[3]) // 2 - 14, T.MUTED if dim else DISABLED)
    put('settab', (dim, title, p2), r2, tab)

    def toggle():
        clear(img, *r3, color=T.CARD)
        draw_toggle(img, r3[2] - 98, (r3[1] + r3[3]) // 2 - 24, on, dim)
    put('settimes', (dim, on), r3, toggle)
    put('settime', (on, active, tuple((t['from'], t['to']) for t in times)), TIME_RECT, lambda: _time_row(img, times, on, active))
