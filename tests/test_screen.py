#!/usr/bin/env python3
"""Prov av skärmens vila (dimma, släcka, väcka) med den riktiga panelen men låtsad tid, bakgrundsbelysning och batteri.
Behöver varken dash eller Home Assistant:  python3 tests/test_screen.py"""
import datetime
import heapq
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from dashpanel import battery, config, display, sleepui as SL, views as V      # noqa: E402
from dashpanel.surface import NullSink, Surface                 # noqa: E402
from dashpanel.ui import Panel                                  # noqa: E402


class Handle(object):
    def __init__(self, fn, args):
        self.fn, self.args, self.dead = fn, args, False

    def cancel(self):
        self.dead = True


class Loop(object):
    """Så mycket av en asyncio-loop som panelen behöver, med tid som bara går när provet säger till."""

    def __init__(self):
        self.t, self.q, self.n = 1000.0, [], 0

    def time(self):
        return self.t

    def call_later(self, delay, fn, *args):
        h = Handle(fn, args)
        self.n += 1
        heapq.heappush(self.q, (self.t + delay, self.n, h))
        return h

    def call_soon(self, fn, *args):
        return self.call_later(0, fn, *args)

    def create_task(self, coro):
        coro.close()

    def run(self, seconds):
        end = self.t + seconds
        while self.q and self.q[0][0] <= end:
            at, _, h = heapq.heappop(self.q)
            self.t = max(self.t, at)
            if not h.dead:
                h.fn(*h.args)
        self.t = end


class Game(object):
    """En spelskärm som bara räknar anropen."""

    def __init__(self):
        self.opened = self.closed = 0

    def open(self):
        self.opened += 1

    def close(self):
        self.closed += 1

    def draw(self, gen):
        pass

    def on_touch(self, *a):
        raise AssertionError('väckningstrycket nådde spelet')

    def save_now(self):
        pass

    stop = save_now


TABS = [{'id': 'ljus', 'title': 'Ljus', 'type': 'lights', 'items': [{'entity_id': 'light.a'}]},
        {'id': 'temp', 'title': 'Temp', 'type': 'sensors', 'items': [{'entity_id': 'sensor.a'}]},
        {'id': 'graf', 'title': 'Graf', 'type': 'graph', 'items': [{'entity_id': 'sensor.a'}]}]
NIGHT = [{'from': '22:00', 'to': '06:00'}]


class ScreenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bl = os.path.join(self.tmp.name, 'bl')
        os.mkdir(self.bl)
        for name, v in (('max_brightness', '10'), ('brightness', '10')):
            with open(os.path.join(self.bl, name), 'w') as f:
                f.write(v)
        self.settings = os.path.join(self.tmp.name, 'settings.json')
        self.calls = []
        self.saved = []
        self.status = 'Charging'
        self.start = datetime.datetime(2026, 12, 8, 12, 0)

    def cfg(self, tabs=TABS, **screen):
        return config.normalize({'tabs': tabs, 'screen': screen})[0]

    def make(self, hhmm='12:00', **screen):
        self.start = datetime.datetime(2026, 12, 8, *map(int, hhmm.split(':')))
        self.loop = Loop()
        t0 = self.loop.t
        self.disp = display.Display(backlight=display.Backlight(self.bl), path=self.settings)
        self.meter = battery.BatteryMeter(read=lambda: (self.status, 3900000, 0))

        async def call(*a):
            self.calls.append(a)

        self.p = Panel(self.loop, Surface(NullSink()), self.cfg(**screen), call,
                       now_fn=lambda: self.start + datetime.timedelta(seconds=self.loop.t - t0),
                       hints={'display': self.disp, 'battery': self.meter.sample,
                              'on_battery': lambda: self.meter.on_battery,
                              'save_config': lambda: self.saved.append(json.loads(json.dumps(self.p.cfg['screen'])))})
        self.p.on_ha_status('connected', None)
        self.p.on_ha_full({'light.a': {'state': 'off', 'attributes': {}},
                           'sensor.a': {'state': '21.5', 'attributes': {'unit_of_measurement': '°C'}}})
        self.p.start()
        return self.p

    def level(self):
        with open(os.path.join(self.bl, 'brightness')) as f:
            return int(f.read())

    def tap(self, x, y):
        self.p.on_touch('down', x, y)
        self.p.on_touch('up', x, y)

    # ------------------------------------------------------------ regeln
    def test_rule(self):
        night = [(22 * 60, 6 * 60), (12 * 60, 13 * 60)]
        for minute, want in ((21 * 60 + 59, 'dim'), (22 * 60, 'off'), (0, 'off'), (5 * 60 + 59, 'off'), (6 * 60, 'dim'),
                             (12 * 60, 'off'), (13 * 60, 'dim')):
            self.assertEqual(display.idle_kind('dim', night, minute, False), want, minute)
        self.assertEqual(display.idle_kind('dim', [], 600, True), 'off')
        self.assertEqual(display.idle_kind('off', [], 600, False), 'off')

    # ------------------------------------------------------------ dimma, släcka, väcka
    def test_default_is_off_as_before(self):
        self.make()
        self.loop.run(61)
        self.assertEqual((self.p.idle, self.level()), ('off', 0))

    def test_dims_on_power_and_first_touch_only_wakes(self):
        self.make(idle='dim', off_times=NIGHT)
        self.loop.run(59)
        self.assertEqual((self.p.idle, self.level()), (None, 10))
        self.loop.run(2)
        self.assertEqual((self.p.idle, self.level()), ('dim', 2))
        r = V.lamp_zones(0, False)['toggle'][0]
        x, y = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        self.tap(x, y)
        self.assertEqual((self.p.idle, self.level(), self.p.pending), (None, 10, {}))
        self.tap(x, y)                          # nästa tryck gäller på riktigt
        self.assertIn('light.a', self.p.pending)
        self.loop.run(61)
        self.assertEqual(self.p.idle, 'dim')    # och vilan kommer tillbaka

    def test_always_off_on_battery(self):
        self.status = 'Discharging'
        self.make(idle='dim')
        self.loop.run(61)
        self.assertEqual((self.p.idle, self.level()), ('off', 0))

    def test_paused_charging_counts_as_power(self):
        self.status = 'Not charging'
        self.make(idle='dim')
        self.loop.run(61)
        self.assertEqual(self.p.idle, 'dim')

    def test_cable_pulled_and_back_while_dimmed(self):
        self.make(idle='dim', idle_tab='temp')
        self.loop.run(61)
        self.status = 'Discharging'
        self.loop.run(10)
        self.assertEqual(self.p.idle, 'dim')    # en enstaka avläsning räcker inte
        self.loop.run(10)
        self.assertEqual((self.p.idle, self.level()), ('off', 0))
        self.status = 'Charging'
        self.loop.run(21)
        self.assertEqual((self.p.idle, self.level(), self.p.tab_idx), ('dim', 2, 1))

    def test_off_time_starts_and_ends_while_idle(self):
        self.make('21:55', idle='dim', off_times=NIGHT, idle_tab='graf')
        self.loop.run(61)
        self.assertEqual((self.p.idle, self.p.tab_idx), ('dim', 2))
        self.loop.run(5 * 60)
        self.assertEqual((self.p.idle, self.level()), ('off', 0))
        self.loop.run(8 * 3600)
        self.assertEqual((self.p.idle, self.level(), self.p.tab_idx), ('dim', 2, 2))
        self.tap(5, 300)
        self.assertEqual((self.p.idle, self.p.tab_idx), (None, 0))

    # ------------------------------------------------------------ sidan i vila och tillbaka
    def test_idle_page_and_back(self):
        self.make(idle='dim', idle_tab='graf')
        self.p.tab_idx = 1
        self.loop.run(61)
        self.assertEqual((self.p.screen, self.p.tab_idx), ('tab', 2))
        self.tap(500, 300)
        self.assertEqual((self.p.screen, self.p.tab_idx), ('tab', 1))

    def test_settings_are_left_but_value_graph_returns(self):
        self.make(idle='dim', idle_tab='ljus')
        self.p._open_settings()
        self.loop.run(61)
        self.tap(500, 300)
        self.assertEqual(self.p.screen, 'tab')
        self.p.tab_idx = 1
        self.p._open_graph(TABS[1]['items'][0])
        self.loop.run(61)
        self.assertEqual((self.p.screen, self.p.tab_idx), ('tab', 0))
        self.tap(500, 300)
        self.assertEqual((self.p.screen, self.p.tab_idx, self.p.graph_item['entity_id']), ('graph', 1, 'sensor.a'))

    def test_game_is_paused_and_resumed(self):
        self.make(idle='dim', idle_tab='temp')
        g = self.p._games['picker'] = Game()
        self.p._open_game()
        self.loop.run(61)
        self.assertEqual((self.p.screen, g.opened, g.closed), ('tab', 1, 1))
        self.tap(500, 300)
        self.assertEqual((self.p.screen, g.opened, g.closed), ('game', 2, 1))

    def test_game_stays_without_idle_page(self):
        self.make(idle='dim')
        g = self.p._games['picker'] = Game()
        self.p._open_game()
        self.loop.run(61)
        self.assertEqual((self.p.idle, self.p.screen, g.closed), ('dim', 'game', 0))
        self.tap(500, 300)
        self.assertEqual((self.p.idle, self.p.screen), (None, 'game'))

    def test_config_saved_while_idle(self):
        self.make(idle='dim', idle_tab='temp')
        self.p.tab_idx = 2
        self.loop.run(61)
        self.p.set_config(self.cfg(idle='dim'))                     # ingen sida längre: tillbaka till den som visades
        self.assertEqual((self.p.idle, self.p.tab_idx), ('dim', 2))
        self.p.set_config(self.cfg(tabs=TABS[:2], idle='off'))      # släck, och fliken man var på är borttagen
        self.assertEqual((self.p.idle, self.level()), ('off', 0))
        self.tap(500, 300)
        self.assertEqual((self.p.idle, self.p.tab_idx), (None, 0))
        self.p.set_config(self.cfg(tabs=[], idle='dim'))
        self.loop.run(61)
        self.tap(500, 300)
        self.assertEqual((self.p.idle, self.p.screen), (None, 'tab'))

    # ------------------------------------------------------------ reglaget med två kulor
    def drag(self, *idx):
        y = V.SLIDER_HIT[0][1] + 20
        xs = [V.slider_cx(0, i) for i in idx]
        self.p.on_touch('down', xs[0], y)
        for x in xs[1:]:
            self.p.on_touch('move', x, y)
        return lambda: self.p.on_touch('up', xs[-1], y)

    def test_two_knobs(self):
        self.make(idle='dim')
        self.p._open_settings()
        up = self.drag(1, 3)                    # den dimmade kulan 20 -> 40 %: syns medan den dras
        self.assertEqual((self.disp.dim_level, self.disp.brightness, self.level()), (40, 100, 4))
        up()
        self.assertEqual(self.level(), 10)
        self.drag(9, 7)()                       # den tända 100 -> 80 %
        self.assertEqual((self.disp.dim_level, self.disp.brightness, self.level()), (40, 80, 8))
        self.drag(7, 0)()                       # kulorna går inte förbi varandra
        self.assertEqual((self.disp.dim_level, self.disp.brightness), (40, 40))
        self.drag(3, 1)()                       # på varandra: åt vänster flyttar den dimmade ...
        self.assertEqual((self.disp.dim_level, self.disp.brightness), (20, 40))
        self.drag(1, 9)()
        self.assertEqual((self.disp.dim_level, self.disp.brightness), (40, 40))
        self.drag(3, 6)()                       # ... och åt höger den tända
        self.assertEqual((self.disp.dim_level, self.disp.brightness), (40, 70))
        with open(self.settings) as f:
            self.assertEqual(json.load(f), {'brightness': 70, 'dim_brightness': 40, 'screen_off_s': 60})
        again = display.Display(backlight=display.Backlight(self.bl), path=self.settings)
        self.assertEqual((again.brightness, again.dim_level, again.off_after), (70, 40, 60))

    def test_one_knob_when_always_off(self):
        self.make()
        self.p._open_settings()
        self.drag(2, 0)()
        self.assertEqual((self.disp.brightness, self.disp.dim_level, self.level()), (10, 10, 1))

    def test_drag_interrupted_by_new_config(self):
        self.make(idle='dim')
        self.p._open_settings()
        up = self.drag(1, 2)
        self.assertEqual(self.level(), 3)
        self.p.set_config(self.cfg(idle='dim'))
        self.assertEqual(self.level(), 10)      # fastnar inte på den dimmade nivån
        up()
        self.loop.run(61)
        self.assertEqual(self.p.idle, 'dim')

    # ------------------------------------------------------------ valen på inställningssidan och sidan Släcktider
    def press(self, *name):
        """Trycker mitt på knappen name (på sidan som visas)."""
        scr = self.p.cfg['screen']
        rects = dict(SL.settings_targets(scr) + [(('open',), SL.OPEN_BTN)] if self.p.screen == 'settings' else SL.targets(scr))
        x0, y0, x1, y1 = rects[name]
        self.tap((x0 + x1) // 2, (y0 + y1) // 2)

    def open_sleep(self):
        self.p._open_settings()
        self.press('open')
        self.assertEqual(self.p.screen, 'sleep')

    def test_settings_buttons(self):
        self.make()
        self.p._open_settings()
        self.press('open')                      # utan dimning finns varken släcktider eller flik att välja
        r = SL.SET_BTN[('tab',)]
        self.tap(r[0] + 50, r[1] + 30)
        self.assertEqual((self.p.screen, self.p.cfg['screen']['idle_tab']), ('settings', ''))
        self.press('dim')
        self.assertEqual((self.p.idle_mode, self.p._dual()), ('dim', True))
        seen = []
        for _ in range(4):
            self.press('tab')
            seen.append(self.p.idle_tab)
        self.assertEqual(seen, ['ljus', 'temp', 'graf', ''])
        self.press('tab')
        self.press('tab')
        self.assertEqual(self.saved, [])
        self.loop.run(3)                        # sparas en gång, när det varit lugnt
        self.assertEqual(self.saved, [{'idle': 'dim', 'idle_tab': 'temp', 'off_times': []}])
        self.loop.run(60)
        self.assertEqual((self.p.idle, self.p.tab_idx), ('dim', 1))
        self.tap(500, 300)
        self.p._open_settings()
        self.press('dim')                       # av igen: släcks, men fliken är ihågkommen
        self.loop.run(61)
        self.assertEqual((self.p.idle, self.level(), self.p.cfg['screen']['idle_tab']), ('off', 0, 'temp'))

    def test_sliders_and_buttons_do_not_overlap(self):
        for row, name in ((0, ('dim',)), (1, ('tab',))):
            s, b = V.SLIDER_HIT[row], SL.SET_BTN[name]
            self.assertLessEqual(s[2], b[0] - 4)
            self.assertLessEqual(V.SLIDER_ROW_RECT[row][2], b[0])
            for i in range(V.SLIDER_N[row]):
                cx = V.slider_cx(row, i)
                self.assertEqual(V.slider_idx_at(row, cx), i)
                self.assertTrue(V.SLIDER_ROW_RECT[row][0] <= cx - 19 and cx + 19 <= V.SLIDER_ROW_RECT[row][2])

    def test_sleep_page(self):
        self.make(idle='dim', idle_tab='graf')
        self.open_sleep()
        self.press('add')
        for _ in range(2):
            self.press('step', 'from', 'h', 1)
        self.press('step', 'from', 'm', -1)
        self.press('step', 'to', 'm', 1)
        want = {'idle': 'dim', 'idle_tab': 'graf', 'off_times': [{'from': '00:55', 'to': '06:05'}]}
        self.assertEqual((self.p.cfg['screen'], self.saved), (want, []))
        self.loop.run(3)
        self.assertEqual(self.saved, [want])
        self.assertEqual(config.normalize({'tabs': TABS, 'screen': want}), (self.cfg(**want), []))
        self.loop.run(60)                       # valen gäller utan omstart, och vilan lämnar sidan
        self.assertEqual((self.p.idle, self.p.tab_idx), ('dim', 2))
        self.tap(500, 300)
        self.assertEqual((self.p.screen, self.p.tab_idx), ('tab', 0))

    def test_sleep_page_slots(self):
        self.make(idle='dim', off_times=NIGHT)
        self.open_sleep()
        for _ in range(3):
            self.press('add')
        self.assertNotIn(('add',), dict(SL.targets(self.p.cfg['screen'])))
        self.press('slot', 1)
        self.press('step', 'from', 'h', -1)
        self.assertEqual([t['from'] for t in self.p.cfg['screen']['off_times']], ['22:00', '21:00', '22:00', '22:00'])
        self.assertEqual(SL.times_text(self.p.cfg['screen']['off_times']), '22:00–06:00 +3')
        self.press('del')
        self.assertEqual([t['from'] for t in self.p.cfg['screen']['off_times']], ['22:00'] * 3)
        for _ in range(3):
            self.press('del')
        self.assertEqual([n for n, _ in SL.targets(self.p.cfg['screen'])], [('add',)])
        self.p.stop()                           # avslut innan det hunnit sparas
        self.assertEqual(self.saved, [{'idle': 'dim', 'idle_tab': '', 'off_times': []}])

    def test_sleep_page_back_and_replaced_config(self):
        self.make(idle='dim')
        self.open_sleep()
        self.press('add')
        self.p.set_config(self.cfg(idle='dim', idle_tab='temp'))    # sparat på redigeringssidan: det gäller
        self.loop.run(5)
        self.assertEqual((self.saved, self.p.cfg['screen']['off_times'], self.p.screen), ([], [], 'sleep'))
        self.tap(60, 46)
        self.assertEqual(self.p.screen, 'settings')
        self.press('open')
        self.p.set_config(self.cfg(idle='off'))                     # utan dimning finns inga släcktider att visa
        self.assertEqual(self.p.screen, 'settings')
        self.tap(60, 46)
        self.assertEqual(self.p.screen, 'tab')

    def test_step_time(self):
        for args, want in ((('23:30', 'h', 1, ''), '00:30'), (('00:30', 'h', -1, ''), '23:30'), (('07:55', 'm', 1, ''), '07:00'),
                           (('07:00', 'm', -1, ''), '07:55'), (('07:03', 'm', 1, ''), '07:05'), (('07:03', 'm', -1, ''), '07:00'),
                           (('05:00', 'h', 1, '06:00'), '07:00')):
            self.assertEqual(SL.step_time(*args), want, args)

    def test_sleep_targets_do_not_overlap(self):
        for n in range(config.MAX_OFF_TIMES + 1):
            rs = SL.targets({'idle': 'dim', 'idle_tab': '', 'off_times': NIGHT * n})
            for i, (a, r) in enumerate(rs):
                self.assertTrue(16 <= r[0] < r[2] <= 1008 and 86 <= r[1] < r[3] <= 556, a)
                for b, q in rs[i + 1:]:
                    self.assertFalse(r[0] < q[2] and q[0] < r[2] and r[1] < q[3] and q[1] < r[3], (a, b))

    # ------------------------------------------------------------ konfigurationen
    def test_config(self):
        self.assertEqual(config.normalize({})[0]['screen'], {'idle': 'off', 'off_times': [], 'idle_tab': ''})
        c, w = config.normalize({'tabs': TABS, 'screen': {'idle': 'dim', 'idle_tab': 'borta', 'off_times': [
            {'from': '7:05', 'to': '08:00'}, {'from': '', 'to': '08:00'}, {'from': '09:00', 'to': '09:00'}, 'x', {'from': '24:00', 'to': 5}]}})
        self.assertEqual(c['screen'], {'idle': 'dim', 'off_times': [{'from': '07:05', 'to': '08:00'}], 'idle_tab': ''})
        self.assertEqual(len(w), 5)
        for bad in (None, [], 'x', {'off_times': 7, 'idle_tab': 3, 'idle': []}):
            self.assertEqual(config.normalize({'screen': bad})[0]['screen'], {'idle': 'off', 'off_times': [], 'idle_tab': ''})


if __name__ == '__main__':
    unittest.main()
