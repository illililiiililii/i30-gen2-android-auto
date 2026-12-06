from importlib.util import find_spec
from pathlib import Path
import sys
from threading import Event
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from view_gd13my import NAVIGATION_MENU_ACK, WindowedRun

if find_spec('pyfatfs') is not None:
    from verify_gd13my_oem_media import OemMediaRun, installer_stage_passed
else:
    OemMediaRun = None


@unittest.skipIf(OemMediaRun is None, 'Requires the OEM bench PyFatFS dependency')
class OemMediaRunTests(unittest.TestCase):
    def test_completion_branch_does_not_hide_failed_marker_removal(self):
        report = {'stop': 'guest_stopped', 'media': {'write_outcomes': {'started': 10, 'completed': 10}},
                  'native_installer': {
            'apply_completion_status': {}, 'apply_common_return_one': {'r0': '0x1'},
            'marker_delete_return': {'r0': '0x0'}}}
        self.assertFalse(installer_stage_passed('applied', report))
        report['native_installer']['marker_delete_return']['r0'] = '0x1'
        self.assertTrue(installer_stage_passed('applied', report))
        report['media']['write_outcomes']['completed'] = 9
        self.assertFalse(installer_stage_passed('applied', report))
        report['media']['write_outcomes']['completed'] = 10
        report['stop'] = 'timeout'
        self.assertFalse(installer_stage_passed('applied', report))

    def test_handoff_can_finish_when_guest_ticks_stop_advancing(self):
        run = OemMediaRun.__new__(OemMediaRun)
        run.ui_commands, run.ui_replay, run.ui_control = [], (), None
        trace = {}
        run.stop_at_installer = trace, 'handoff_second_send', 100
        run.closing = Event()
        run.clock_ticks = lambda: 51
        run.idle_blocked = True
        run.service_panel()
        self.assertFalse(run.closing.is_set())

        trace['handoff_second_send'] = {'ticks': 50}
        run.idle_blocked = False
        run.service_panel()
        self.assertFalse(run.closing.is_set())
        run.idle_blocked = True
        run.service_panel()
        self.assertTrue(run.closing.is_set())

    def test_menu_event_without_menu_pixels_does_not_finish(self):
        run = OemMediaRun.__new__(OemMediaRun)
        run.stock_menu = {'consent_tap': 30, 'menu': 40}
        run.uart = Mock(output=NAVIGATION_MENU_ACK + b'\nCShotMngr::CreateShot(24)')
        run.display = Mock()
        run.display.scanout_matches.side_effect = [False, True]
        run.clock_ticks = lambda: 50
        run.closing = Event()
        with patch.object(WindowedRun, 'publish_frame'):
            run.publish_frame()
            self.assertEqual(run.stock_menu['menu_event'], 50)
            self.assertFalse(run.closing.is_set())
            run.publish_frame()
            self.assertEqual(run.stock_menu['menu_rendered'], 50)
            self.assertTrue(run.closing.is_set())
