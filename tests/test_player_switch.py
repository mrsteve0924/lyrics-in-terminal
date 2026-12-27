import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from lyrics import util
from lyrics.config import Config
from lyrics.sync import LyricsData

with patch.dict(sys.modules, {'dbus': types.ModuleType('dbus')}):
    player_module = importlib.import_module('lyrics.player')
    window_module = importlib.import_module('lyrics.window')

Player = player_module.Player
Window = window_module.Window
Key = window_module.Key


class PlayerSwitchTests(unittest.TestCase):
    def setUp(self):
        with patch.object(Player, 'update', return_value=False):
            self.player = Player('firefox', True, ['localhost', 6600, ''])
        self.player.mpd_enabled = False
        self.interfaces = {}
        self.bus = Mock()
        self.bus.get_object.side_effect = lambda service, path: self.interfaces[service]
        fake_dbus = types.SimpleNamespace(
            SessionBus=Mock(return_value=self.bus),
            Interface=lambda obj, interface: obj,
            exceptions=types.SimpleNamespace(DBusException=RuntimeError))
        self.patch = patch.object(player_module, 'dbus', fake_dbus)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        lyrics = patch.object(util, 'get_lyrics_data',
                              return_value=LyricsData(['Example line'], [2]))
        lyrics.start()
        self.addCleanup(lyrics.stop)

    def add_player(self, name, status='Playing', title='Song'):
        interface = Mock()
        state = {'status': status, 'title': title}

        def get_property(interface_name, prop, **kwargs):
            if prop == 'PlaybackStatus':
                return state['status']
            if prop == 'Metadata':
                return {'xesam:title': state['title'], 'xesam:artist': ['Artist'],
                        'xesam:album': 'Album', 'mpris:trackid': '/same-id'}
            if prop == 'Position':
                return 4000000
            raise KeyError(prop)

        interface.Get.side_effect = get_property
        self.interfaces['org.mpris.MediaPlayer2.' + name] = interface
        self.bus.list_names.return_value = list(self.interfaces)
        return interface, state

    def test_cycle_pins_paused_player_and_wraps_in_stable_order(self):
        vlc, _ = self.add_player('vlc', 'Paused')
        firefox, _ = self.add_player('firefox')
        self.assertTrue(self.player.cycle_player())
        self.assertEqual(self.player.player_name, 'vlc')
        self.assertIs(self.player.player_interface, vlc)
        self.assertFalse(self.player.autoswitch)
        self.assertTrue(self.player.running)
        self.assertEqual(self.player.position, 4)
        self.player.update()
        self.assertEqual(self.player.player_name, 'vlc')
        self.assertTrue(self.player.cycle_player())
        self.assertEqual(self.player.player_name, 'firefox')
        self.assertIs(self.player.player_interface, firefox)

    def test_switch_refreshes_identical_metadata_and_resets_timing(self):
        self.add_player('firefox')
        self.add_player('vlc')
        self.player.track.alignment = 2
        self.player.cycle_player()
        old_track = self.player.track
        self.player.cycle_player()
        self.assertIsNot(old_track, self.player.track)
        self.assertEqual(self.player.track.alignment, 2)
        self.assertEqual(self.player.track.timestamps, [2])

    def test_closed_current_player_selects_first_remaining_player(self):
        self.player.player_name = 'closed-player'
        self.add_player('vlc')
        self.player.cycle_player()
        self.assertEqual(self.player.player_name, 'vlc')

    def test_discovery_skips_broken_services_and_non_players(self):
        self.add_player('broken')[0].Get.side_effect = RuntimeError('Closed')
        self.add_player('vlc', 'Stopped')
        self.bus.list_names.return_value += ['org.example.Service']
        self.assertEqual([name for name, _ in self.player.get_players()], ['vlc'])

    def test_no_players_preserves_selection_mode_and_lyrics(self):
        self.bus.list_names.return_value = []
        old_track = self.player.track
        self.assertFalse(self.player.cycle_player())
        self.assertEqual(self.player.player_name, 'firefox')
        self.assertTrue(self.player.autoswitch)
        self.assertIs(self.player.track, old_track)

    def test_single_player_can_be_pinned(self):
        self.add_player('firefox')
        self.assertTrue(self.player.cycle_player())
        self.assertEqual(self.player.player_name, 'firefox')
        self.assertFalse(self.player.autoswitch)

    def test_missing_metadata_does_not_retain_previous_lyrics(self):
        self.add_player('vlc', title='')
        self.player.track.lyrics = ['Old lyrics']
        self.player.cycle_player()
        self.assertIsNone(self.player.track.trackid)
        self.assertFalse(self.player.track.has_timing)
        self.assertIn('Waiting', self.player.track.get_text())

    def test_disappearing_pinned_player_does_not_fall_back_to_mpd(self):
        interface, _ = self.add_player('vlc')
        self.player.cycle_player()
        interface.Get.side_effect = RuntimeError('Closed')
        self.player.mpd_enabled = True
        with patch.object(self.player, 'mpd_active') as mpd_active:
            self.assertFalse(self.player.update())
        self.assertEqual(self.player.player_name, 'vlc')
        self.assertFalse(self.player.running)
        mpd_active.assert_not_called()

    def test_automatic_selection_moves_after_current_player_pauses(self):
        firefox, state = self.add_player('firefox')
        self.add_player('vlc')
        self.player.player_interface = firefox
        self.player.running = True
        self.player.update()
        self.assertEqual(self.player.player_name, 'firefox')
        state['status'] = 'Paused'
        self.player.update()
        self.assertEqual(self.player.player_name, 'vlc')

    def test_native_mpd_is_discovered_without_session_bus_and_reuses_connection(self):
        player_module.dbus.SessionBus.side_effect = RuntimeError('No bus')
        self.player.mpd_enabled = True
        client = Mock()
        client.status.return_value = {'state': 'pause', 'elapsed': '3'}
        client.currentsong.return_value = {'artist': 'Artist', 'title': 'Song', 'id': '1'}
        with patch.object(player_module, 'mpd', return_value=client, create=True):
            self.assertTrue(self.player.cycle_player())
            self.assertEqual(self.player.player_name, 'mpd')
            self.assertEqual(self.player.position, 3)
            self.assertFalse(self.player.autoswitch)
            self.assertTrue(self.player.running)
            self.player.update()
        client.connect.assert_called_once_with('localhost', 6600)

    def test_unreachable_mpd_does_not_hide_mpris_players(self):
        self.player.mpd_enabled = True
        self.add_player('vlc')
        client = Mock()
        client.connect.side_effect = RuntimeError('Offline')
        with patch.object(player_module, 'mpd', return_value=client, create=True):
            self.assertEqual([name for name, _ in self.player.get_players()], ['vlc'])
        self.assertIsNone(self.player._mpd_client)


class SwitchingInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.key = Key()
        self.window = Window.__new__(Window)
        self.window.player = Mock(running=False, autoswitch=False)
        self.window.stdscr = Mock()
        self.window.update_track = Mock()

    def test_cycle_key_works_while_player_is_unavailable(self):
        self.window.current_pos = 20
        self.window.autoscroll_suspended = True
        self.window.player.cycle_player.return_value = True
        self.key.input(self.window, ord('\t'))
        self.window.player.cycle_player.assert_called_once_with()
        self.window.update_track.assert_called_once_with()
        self.assertEqual(self.window.current_pos, 0)
        self.assertFalse(self.window.autoscroll_suspended)

    def test_failed_cycle_does_not_reset_scrolling(self):
        self.window.current_pos = 20
        self.window.autoscroll_suspended = True
        self.window.player.cycle_player.return_value = False
        self.key.input(self.window, ord('\t'))
        self.window.update_track.assert_not_called()
        self.assertEqual(self.window.current_pos, 20)
        self.assertTrue(self.window.autoscroll_suspended)

    def test_auto_toggle_forces_rediscovery_after_manual_selection(self):
        self.key.input(self.window, ord('a'))
        self.assertTrue(self.window.player.autoswitch)
        self.assertFalse(self.window.player.running)
        self.assertIsNone(self.window.player.player_interface)

    def test_old_configuration_gets_tab_without_rewriting_and_can_override_it(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'lyrics.cfg'
            old = '[BINDINGS]\nquit=q\n'
            path.write_text(old)
            self.assertEqual(Config('BINDINGS', path)['cycle-player'], ord('\t'))
            self.assertEqual(path.read_text(), old)
            path.write_text(old + 'cycle-player=c\n')
            self.assertEqual(Config('BINDINGS', path)['cycle-player'], ord('c'))

    def test_main_dispatches_keys_when_no_player_is_running(self):
        window = self.window
        window.keys = self.key
        window.stdscr.getch.side_effect = [ord('\t'), ord('q')]
        window.stdscr.getmaxyx.return_value = (12, 80)
        window.poll_interval = Mock(return_value=1500)
        window.set_statusbar = Mock()
        window.player.update.return_value = False
        window.player.cycle_player.return_value = False
        window.width = 80
        with patch('lyrics.window.time.monotonic', return_value=0):
            window.main()
        window.player.cycle_player.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
