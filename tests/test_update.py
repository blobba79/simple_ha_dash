#!/usr/bin/env python3
"""Prov av knappen Uppdatera: kolla först, fråga sedan, installera bara vid ja. Den riktiga panelen och updater.Updater, men
en låtsad systemd-run och uppdaterare (bara loggen och avslutskoden).  python3 tests/test_update.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_screen import Loop, TABS                              # noqa: E402
from dashpanel import __version__, config, updater, views as V  # noqa: E402
from dashpanel.surface import NullSink, Surface                 # noqa: E402
from dashpanel.ui import Panel                                  # noqa: E402

NEW = '12:00:01 hämtar main från https://x\n12:00:03 ny version: 0123456789ab (2026-12-08) "Version 9.9: något "nytt""\n' \
      '12:00:09 kontroll ok: 30 Python-filer tolkade, dashpanel.app går att importera\n' \
      '12:00:09 --dry-run: skulle byta aaaaaaaaaaaa → 0123456789ab (inget ändrat)\n'
SAME = '12:00:01 hämtar main från https://x\n12:00:03 redan på senaste versionen: aaaaaaaaaaaa\n'


class Fake(updater.Updater):
    """Uppdateraren utan systemd: antecknar starterna, provet skriver loggen och avslutskoden."""

    def __init__(self, d):
        super().__init__(app_dir=d, update_bin=__file__, run_dir=d, marker=os.path.join(d, 'update.json'))
        self.starts, self.answer = [], ('started', '')

    async def start(self, check=False):
        self.starts.append('check' if check else 'apply')
        self._remove(self.rc_file, self.log_file)
        return self.answer

    def done(self, rc, log):
        with open(self.log_file, 'w', encoding='utf-8') as f:
            f.write(log)
        with open(self.rc_file, 'w') as f:
            f.write('%d\n' % rc)


class TaskLoop(Loop):
    def create_task(self, coro):
        try:
            coro.send(None)
        except StopIteration:
            return
        raise AssertionError('väntade på något')


class UpdateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.u = Fake(tmp.name)
        self.loop = TaskLoop()

        async def call(*a):
            pass
        self.p = Panel(self.loop, Surface(NullSink()), config.normalize({'tabs': TABS})[0], call, hints={'updater': self.u})
        self.p.start()
        self.p._open_settings()

    def tap(self, r):
        x, y = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        self.p.on_touch('down', x, y)
        self.p.on_touch('up', x, y)

    def search(self, rc=None, log=''):
        self.tap(V.SBTN['update'])
        self.assertEqual((self.p.screen, self.p.update_state['title']), ('bye', updater.SEARCH_TITLE))
        if rc is not None:
            self.u.done(rc, log)
            self.loop.run(1.1)

    def test_new_version_asks_then_installs(self):
        self.search(0, NEW)
        self.assertEqual((self.p.screen, self.p.confirm_kind, self.u.starts), ('confirm', 'update', ['check']))
        self.assertIn('Version 9.9: något "nytt" (2026-12-08, 0123456)', self.p.new_version)
        self.assertIn('Nu körs version %s.' % __version__, self.p.new_version)
        self.tap(V.CBTN['ok'])
        self.assertEqual((self.p.screen, self.u.starts, self.p.update_state['title']), ('bye', ['check', 'apply'], updater.FETCH_TITLE))
        self.loop.run(3)
        self.assertEqual(self.p.screen, 'bye')

    def test_no_means_nothing_happens(self):
        self.search(0, NEW)
        self.tap(V.CBTN['cancel'])
        self.loop.run(5)
        self.assertEqual((self.p.screen, self.u.starts), ('settings', ['check']))

    def test_no_question_without_new_version(self):
        for rc, log, title, part in (
                (0, SAME, 'Du har senaste versionen', 'Version'),
                (0, 'hoppar över 0123: den har tidigare misslyckats', updater.FAIL_TITLE, 'hoppas över'),
                (1, '12:00:01 FEL: git fetch misslyckades (128): ingen kontakt\n', updater.FAIL_TITLE, 'ingen kontakt'),
                (1, NEW.split('12:00:09')[0] + 'avvisad före bytet: trasig\n', updater.FAIL_TITLE, 'trasig'),
                (updater.RC_NEEDS_OK, NEW, updater.FAIL_TITLE, 'tjänstefilen'),
                (updater.RC_DRIFT, 'NEKAD: x', updater.FAIL_TITLE, 'för hand')):
            self.search(rc, log)
            st = self.p.update_state
            self.assertEqual((self.p.screen, st['title'], st['done']), ('bye', title, True))
            self.assertIn(part, st['sub'])
            self.tap((0, 0, 1024, 600))
            self.assertEqual(self.p.screen, 'settings')
        self.assertNotIn('apply', self.u.starts)

    def test_cancel_search(self):
        self.search()
        self.tap((0, 0, 1024, 600))
        self.assertEqual(self.p.screen, 'settings')
        self.u.done(0, NEW)                     # svaret som kommer efteråt frågar ingenting
        self.loop.run(5)
        self.assertEqual(self.p.screen, 'settings')
        self.u.answer = ('busy', 'En uppdatering pågår redan.')
        self.tap(V.SBTN['update'])
        self.assertTrue(self.p.update_state['done'])
        self.assertIn('pågår redan', self.p.update_state['sub'])

    def test_install_cannot_be_cancelled(self):
        self.search(0, NEW)
        self.tap(V.CBTN['ok'])
        self.tap((0, 0, 1024, 600))
        self.assertEqual(self.p.screen, 'bye')


if __name__ == '__main__':
    unittest.main()
