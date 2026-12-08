"""Sidan Dimma och släck (öppnas från inställningssidan): vad skärmen gör när ingen rört den. Samma val som på
redigeringssidan (screen i konfigurationen): dimma ner eller släck alltid, vilken flik som visas i dimmat läge och
tiderna då skärmen släcks helt. Här finns måtten, vad ett tryck träffar, ändringarna och ritningen; ui.py sköter resten."""
import copy

from . import theme as T
from .config import MAX_OFF_TIMES, minutes
from .gfx import bbox, blend, fit, icon, text, text_width
from .views import clear, fmt_seconds

TITLE = 'Dimma och släck'
OPEN_BTN = (540, 16, 796, 76)               # knappen på inställningssidan, mellan rubriken och klockan
CARD_MODE = (16, 86, 1008, 196)
CARD_PAGE = (16, 208, 1008, 328)
CARD_TIMES = (16, 340, 1008, 556)
MODE_BTN = {'dim': (564, 109, 772, 173), 'off': (784, 109, 992, 173)}
PAGE_Y = (254, 314)
SLOT_Y = (384, 444)
SLOT_W, SLOT_GAP = 184, 12
DEL_BTN = (832, 384, 992, 444)
STEP_Y = (470, 534)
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


def change(screen, name, slot):
    """Ett tryck på name -> (ny screen, vald tid)."""
    s = copy.deepcopy(screen)
    times = s['off_times']
    kind = name[0]
    if kind == 'mode':
        s['idle'] = name[1]
    elif kind == 'page':
        s['idle_tab'] = name[1]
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
def page_rects(tabs):
    """[(flikens id, text, ruta)]: först sidan som redan visas, sedan flikarna."""
    names = [('', 'Sidan som visas')] + [(t['id'], t['title']) for t in tabs]
    n = len(names)
    w = min(260, (960 - 12 * (n - 1)) // n)
    return [(k, s, (32 + i * (w + 12), PAGE_Y[0], 32 + i * (w + 12) + w, PAGE_Y[1])) for i, (k, s) in enumerate(names)]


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


def targets(screen, tabs):
    """Allt som går att trycka på just nu: [(namn, ruta)]."""
    out = [(('mode', k), r) for k, r in MODE_BTN.items()]
    if screen['idle'] != 'dim':
        return out
    out += [(('page', k), r) for k, _, r in page_rects(tabs)]
    n = len(screen['off_times'])
    out += [(('slot', i), slot_rect(i)) for i in range(n)]
    if n < MAX_OFF_TIMES:
        out.append((('add',), slot_rect(n)))
    if n:
        out.append((('del',), DEL_BTN))
        for end in ('from', 'to'):
            out += [(('step', end, part, sign), r) for part, sign, r in step_rects(end)]
    return out


# ---------------------------------------------------------------- ritning
def _button(img, r, label, on=False, pressed=False, color=None, size=20):
    fill, border, col = (T.BLUE_BG, T.BLUE, T.TEXT) if on else (T.BTN_BG, T.CARD_BORDER, color or T.MUTED)
    if pressed:
        fill = blend(fill, (255, 255, 255), 0.09)
    clear(img, *r, color=T.CARD)
    bbox(img, r[0], r[1], r[2], r[3], 16, fill, border, 2)
    s = fit(label, 500, size, r[2] - r[0] - 20)
    text(img, (r[0] + r[2] - text_width(s, 500, size)) / 2.0, (r[1] + r[3]) // 2 + 7, s, 500, size, col)


def draw_open_button(img, pressed=False):
    x0, y0, x1, y1 = OPEN_BTN
    clear(img, x0, y0, x1, y1)
    bbox(img, x0, y0, x1, y1, 18, blend(T.CARD, (255, 255, 255), 0.07) if pressed else T.CARD, T.CARD_BORDER, 2)
    icon(img, 'Brightness6', 28, x0 + 16, 32, T.BLUE_L)
    text(img, x0 + 54, 53, TITLE, 500, 20, T.TEXT)
    icon(img, 'ChevronRight', 28, x1 - 36, 32, T.MUTED)


def _card(img, r):
    clear(img, *r)
    bbox(img, r[0], r[1], r[2], r[3], 20, T.CARD, T.CARD_BORDER, 1)


def draw(img, put, screen, tabs, slot, off_after, pressed):
    """Ritar sidan. put(id, nyckel, ruta, funktion) ritar bara om det som ändrats; pressed: namnet på det som trycks."""
    dim = screen['idle'] == 'dim'
    times = screen['off_times']

    def btn(name, r, label, on=False, color=None, size=20):
        pr = pressed == name
        put(('sl', name), (r, label, on, pr, dim), r, lambda: _button(img, r, label, on, pr, color, size))

    def mode_card():
        _card(img, CARD_MODE)
        text(img, 36, 134, 'När ingen rört skärmen på %s' % fmt_seconds(off_after), 500, 21, T.TEXT)
        text(img, 36, 163, 'På batteri släcks skärmen alltid.' if dim else 'Skärmen släcks helt, även när plattan har ström.', 400, 17, T.MUTED)
    put('slmode', (dim, off_after), CARD_MODE, mode_card)
    btn(('mode', 'dim'), MODE_BTN['dim'], 'Dimma ner', dim)
    btn(('mode', 'off'), MODE_BTN['off'], 'Släck alltid', not dim)

    def page_card():
        _card(img, CARD_PAGE)
        text(img, 36, 239, 'Visa när skärmen är dimmad', 400, 18, T.MUTED)

    def times_card():
        _card(img, CARD_TIMES)
        text(img, 36, 371, 'Släck helt under de här tiderna', 400, 18, T.MUTED)
        if not times:
            text(img, 36, 508, 'Inga tider valda: skärmen dimmas dygnet runt.', 400, 18, T.FOOT)
            return
        for end, label in (('from', 'Från'), ('to', 'Till')):
            text(img, STEP_X[end] - 14, 509, label, 500, 20, T.TEXT, anchor='rs')
            text(img, STEP_X[end] + 2 * STEP_BTN + STEP_NUM + 3, 510, ':', 500, 24, T.TEXT)

    if not dim:
        area = (16, CARD_PAGE[1], 1008, CARD_TIMES[3])

        def off_info():
            clear(img, *area)
            text(img, 36, 250, 'Välj Dimma ner för att ställa in släcktider och vilken sida som visas.', 400, 18, T.FOOT)
        put('sloff', True, area, off_info)
        return
    put('slpage', True, CARD_PAGE, page_card)
    pages = page_rects(tabs)
    cur = screen['idle_tab'] if any(k == screen['idle_tab'] for k, _, _ in pages) else ''
    for k, label, r in pages:
        btn(('page', k), r, label, k == cur)
    put('sltimes', True, CARD_TIMES, times_card)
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
                    text(img, (nr[0] + nr[2] - text_width(s, 500, 26)) / 2.0, 511, s, 500, 26, T.TEXT)
                put(('slnum', end, part), s, nr, num)
