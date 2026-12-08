"""Skärmens vila på panelen: samma val som på redigeringssidan (screen i konfigurationen). Dimma på/av och vilken flik som
visas i dimmat läge ställs in med varsin knapp bredvid reglagen på inställningssidan. Klockslagen då skärmen släcks helt har
en egen sida, Släcktider, som öppnas från samma sida. Här finns måtten, vad ett tryck träffar, ändringarna och ritningen;
ui.py sköter resten."""
import copy

from . import theme as T
from .config import MAX_OFF_TIMES, minutes
from .gfx import bbox, blend, fit, icon, text, text_width
from .views import SLIDER_ROWS, clear, draw_toggle

TITLE = 'Släcktider'
OPEN_BTN = (540, 16, 796, 76)               # knappen på inställningssidan, mellan rubriken och klockan (när skärmen dimmas)
SET_BTN = {('dim',): (752, SLIDER_ROWS[0] + 9, 992, SLIDER_ROWS[0] + 75),       # till höger om ljusstyrkan
           ('tab',): (752, SLIDER_ROWS[1] + 9, 992, SLIDER_ROWS[1] + 75)}       # till höger om tiden
SAME_PAGE = 'Sidan som visas'
DISABLED = (84, 84, 84)

CARD = (16, 86, 1008, 376)
SLOT_Y = (142, 206)
SLOT_W, SLOT_GAP = 184, 12
DEL_BTN = (832, 142, 992, 206)
STEP_Y = (240, 304)
STEP_X = {'from': 92, 'to': 612}            # där stegknapparna börjar: [-] timme [+] : [-] minut [+]
STEP_BTN, STEP_NUM, STEP_SEP = 64, 56, 12
STEP_MIN = 5                                # minuterna ändras i femsteg
NEW_TIME = {'from': '22:00', 'to': '06:00'}


# ---------------------------------------------------------------- ändringar (ger en ny screen-dict, rör inte den gamla)
def step_time(hhmm, part, sign, other):
    """Klockslaget ett steg upp eller ned: timmen eller minuten (till närmaste femtal), runt varvet utan att den andra
    delen ändras. Blir aldrig samma som other (en tid som börjar och slutar samtidigt säger ingenting)."""
    h, m = divmod(minutes(hhmm), 60)
    while True:
        if part == 'h':
            h = (h + sign) % 24
        else:
            m = ((m // STEP_MIN + 1) if sign > 0 else -(-m // STEP_MIN) - 1) * STEP_MIN % 60
        out = '%02d:%02d' % (h, m)
        if out != other:
            return out


def next_tab(cur, tabs):
    """Nästa val för fliken i dimmat läge: sidan som visas, sedan flikarna i ordning och runt igen."""
    ids = [''] + [t['id'] for t in tabs]
    return ids[(ids.index(cur) + 1) % len(ids)] if cur in ids else ''


def change(screen, name, slot, tabs):
    """Ett tryck på name -> (ny screen, vald tid)."""
    s = copy.deepcopy(screen)
    times = s['off_times']
    kind = name[0]
    if kind == 'dim':
        s['idle'] = 'off' if s['idle'] == 'dim' else 'dim'
    elif kind == 'tab':
        s['idle_tab'] = next_tab(s['idle_tab'], tabs)
    elif kind == 'slot':
        slot = name[1]
    elif kind == 'add' and len(times) < MAX_OFF_TIMES:
        times.append(dict(NEW_TIME))
        slot = len(times) - 1
    elif kind == 'del' and slot < len(times):
        del times[slot]
        slot = max(0, min(slot, len(times) - 1))
    elif kind == 'step' and slot < len(times):
        t, end = times[slot], name[1]
        t[end] = step_time(t[end], name[2], name[3], t['to' if end == 'from' else 'from'])
    return s, slot


# ---------------------------------------------------------------- mått och tryckytor
def slot_rect(i):
    x = 32 + i * (SLOT_W + SLOT_GAP)
    return (x, SLOT_Y[0], x + SLOT_W, SLOT_Y[1])


def step_rects(end):
    """[(del, tecken, ruta)] för från- eller tilltiden."""
    out, x = [], STEP_X[end]
    for part in ('h', 'm'):
        out.append((part, -1, (x, STEP_Y[0], x + STEP_BTN, STEP_Y[1])))
        x += STEP_BTN + STEP_NUM
        out.append((part, 1, (x, STEP_Y[0], x + STEP_BTN, STEP_Y[1])))
        x += STEP_BTN + STEP_SEP
    return out


def settings_targets(screen):
    """Knapparna bredvid reglagen på inställningssidan: [(namn, ruta)]. Fliken går bara att välja när skärmen dimmas."""
    return [(n, r) for n, r in SET_BTN.items() if n == ('dim',) or screen['idle'] == 'dim']


def targets(screen):
    """Allt som går att trycka på på sidan Släcktider just nu: [(namn, ruta)]."""
    n = len(screen['off_times'])
    out = [(('slot', i), slot_rect(i)) for i in range(n)]
    if n < MAX_OFF_TIMES:
        out.append((('add',), slot_rect(n)))
    if n:
        out.append((('del',), DEL_BTN))
        for end in ('from', 'to'):
            out += [(('step', end, part, sign), r) for part, sign, r in step_rects(end)]
    return out


# ---------------------------------------------------------------- ritning
def _box(img, r, pressed, fill=T.BTN_BG, border=T.CARD_BORDER, bg=T.CARD):
    clear(img, *r, color=bg)
    bbox(img, r[0], r[1], r[2], r[3], 16, blend(fill, (255, 255, 255), 0.09) if pressed else fill, border, 2)


def _button(img, r, label, on=False, pressed=False, color=None, size=20):
    _box(img, r, pressed, *((T.BLUE_BG, T.BLUE) if on else ()))
    s = fit(label, 500, size, r[2] - r[0] - 20)
    text(img, (r[0] + r[2] - text_width(s, 500, size)) / 2.0, (r[1] + r[3]) // 2 + 7, s, 500, size,
         T.TEXT if on else (color or T.MUTED))


def times_text(times):
    """Släcktiderna i korthet: "22:00–06:00", "22:00–06:00 +1" eller "Inga"."""
    if not times:
        return 'Inga'
    s = '%s–%s' % (times[0]['from'], times[0]['to'])
    return s if len(times) == 1 else '%s +%d' % (s, len(times) - 1)


def draw_settings(img, put, screen, tabs, pressed):
    """Det som hör till vilan på inställningssidan: Dimma ner (på/av), fliken i dimmat läge och knappen Släcktider."""
    dim = screen['idle'] == 'dim'
    title = next((t['title'] for t in tabs if t['id'] == screen['idle_tab']), SAME_PAGE)
    r1, r2 = SET_BTN[('dim',)], SET_BTN[('tab',)]
    p1, p2, p3 = (pressed == n for n in (('dim',), ('tab',), ('open',)))

    def mode():
        _box(img, r1, p1)
        text(img, r1[0] + 18, (r1[1] + r1[3]) // 2 + 7, 'Dimma ner', 500, 20, T.TEXT)
        draw_toggle(img, r1[2] - 98, (r1[1] + r1[3]) // 2 - 24, dim)
    put('setdim', (dim, p1), r1, mode)

    def tab():
        _box(img, r2, p2)
        text(img, r2[0] + 18, r2[1] + 27, 'Visa när dimmad', 400, 15, T.MUTED if dim else DISABLED)
        text(img, r2[0] + 18, r2[1] + 51, fit(title, 500, 20, r2[2] - r2[0] - 64), 500, 20, T.TEXT if dim else DISABLED)
        icon(img, 'ChevronRight', 28, r2[2] - 38, (r2[1] + r2[3]) // 2 - 14, T.MUTED if dim else DISABLED)
    put('settab', (dim, title, p2), r2, tab)

    times = times_text(screen['off_times']) if dim else None

    def opener():
        clear(img, *OPEN_BTN)
        if times is None:
            return                          # utan dimning släcks skärmen alltid: inga tider att välja
        x0, y0, x1, y1 = OPEN_BTN
        bbox(img, x0, y0, x1, y1, 18, blend(T.CARD, (255, 255, 255), 0.07) if p3 else T.CARD, T.CARD_BORDER, 2)
        icon(img, 'MonitorOff', 28, x0 + 16, 32, T.BLUE_L)
        text(img, x0 + 58, 41, TITLE, 400, 15, T.MUTED)
        text(img, x0 + 58, 64, times, 500, 20, T.TEXT)
        icon(img, 'ChevronRight', 28, x1 - 36, 32, T.MUTED)
    put('setopen', (times, p3), OPEN_BTN, opener)


def draw(img, put, screen, slot, pressed):
    """Ritar sidan Släcktider. put(id, nyckel, ruta, funktion) ritar bara om det som ändrats; pressed: det som trycks."""
    times = screen['off_times']

    def btn(name, r, label, on=False, color=None, size=20):
        pr = pressed == name
        put(('sl', name), (r, label, on, pr), r, lambda: _button(img, r, label, on, pr, color, size))

    def card():
        clear(img, *CARD)
        bbox(img, CARD[0], CARD[1], CARD[2], CARD[3], 20, T.CARD, T.CARD_BORDER, 1)
        text(img, 36, 124, 'Släck skärmen helt under de här tiderna', 500, 21, T.TEXT)
        text(img, 36, 350, ('Övriga tider dimmas skärmen om plattan har ström. ' if times else '') + 'På batteri släcks den alltid.',
             400, 17, T.MUTED)
        if not times:
            text(img, 36, 279, 'Inga tider valda: skärmen dimmas dygnet runt.', 400, 18, T.FOOT)
            return
        for end, label in (('from', 'Från'), ('to', 'Till')):
            text(img, STEP_X[end] - 14, STEP_Y[0] + 39, label, 500, 20, T.TEXT, anchor='rs')
            text(img, STEP_X[end] + 2 * STEP_BTN + STEP_NUM + 3, STEP_Y[0] + 40, ':', 500, 24, T.TEXT)
    put('sltimes', True, CARD, card)
    for i, t in enumerate(times):
        btn(('slot', i), slot_rect(i), '%s–%s' % (t['from'], t['to']), i == slot)
    if len(times) < MAX_OFF_TIMES:
        btn(('add',), slot_rect(len(times)), '+ Lägg till', color=T.BLUE_L)
    if not times:
        return
    btn(('del',), DEL_BTN, 'Ta bort', color=T.RED)
    for end in ('from', 'to'):
        hh, mm = times[slot][end].split(':')
        for part, sign, r in step_rects(end):
            btn(('step', end, part, sign), r, '+' if sign > 0 else '−', color=T.TEXT, size=30)
            if sign < 0:
                s = hh if part == 'h' else mm
                nr = (r[2], r[1], r[2] + STEP_NUM, r[3])

                def num(nr=nr, s=s):
                    clear(img, *nr, color=T.CARD)
                    text(img, (nr[0] + nr[2] - text_width(s, 500, 26)) / 2.0, nr[1] + 41, s, 500, 26, T.TEXT)
                put(('slnum', end, part), s, nr, num)
