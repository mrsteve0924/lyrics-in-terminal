import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from lyrics import util
from lyrics.config import Config
from lyrics.sync import LyricsData, parse_lrc, align_timing, valid_timestamps
from lyrics.track import Track

with patch.dict(sys.modules, {'dbus': types.ModuleType('dbus')}):
    player_module = importlib.import_module('lyrics.player')
    Window = importlib.import_module('lyrics.window').Window
Player = player_module.Player


class LrcTests(unittest.TestCase):
    def test_fractional_timestamps_repeats_and_playback_order(self):
        data = parse_lrc('[00:20.500]Last\n[00:01.23] [00:10.000]Repeat')
        self.assertEqual(data.lines, ['Repeat', 'Repeat', 'Last'])
        self.assertEqual(data.timestamps, [1.23, 10, 20.5])

    def test_offset_metadata_word_tags_and_blank_cues(self):
        data = parse_lrc('\ufeff[ar:Artist]\n[offset:500]\n'
                         '[00:01.000]<00:01.000>First <00:01.500>line\n[00:02.00]')
        self.assertEqual(data.lines, ['First line', ''])
        self.assertEqual(data.timestamps, [0.5, 1.5])

    def test_negative_offset_delays_cues(self):
        self.assertEqual(parse_lrc('[offset:-250]\n[00:01.00]Line').timestamps, [1.25])

    def test_untimed_or_invalid_input_has_no_timing(self):
        for text in (None, 'Plain text', '[00:99.00]Invalid', '[00:01.00]'):
            self.assertEqual(parse_lrc(text).timestamps, [])

    def test_invalid_sidecar_timestamps_are_rejected(self):
        for stamps in ([1, 0], [float('nan'), 2], [-1, 2], [True, 2], [1], '1,2'):
            self.assertFalse(valid_timestamps(stamps, ['One', 'Two']))

    def test_alignment_preserves_cached_paragraphs_and_spacing(self):
        data = align_timing([' First  line ', '', 'Second line'],
                            parse_lrc('[00:01.00]First line\n[00:05.00]Second line'))
        self.assertEqual(data.lines, [' First  line ', '', 'Second line'])
        self.assertEqual(data.timestamps, [1, None, 5])


class TimingCacheTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.cache = patch.object(util, 'CACHE_PATH', Path(self.directory.name))
        self.cache.start()
        self.addCleanup(self.cache.stop)
        self.request = patch.object(util.requests, 'get')
        self.get = self.request.start()
        self.addCleanup(self.request.stop)
        self.cooldown = patch.object(util, '_lrclib_retry_at', 0)
        self.cooldown.start()
        self.addCleanup(self.cooldown.stop)
        response = Mock(status_code=200, headers={})
        response.json.return_value = {
            'plainLyrics': 'Different plain-text layout',
            'syncedLyrics': '[00:01.00]First line\n[00:05.00]Second line',
        }
        self.get.return_value = response
        self.name = 'Example Artist - Example Song'
        self.path = Path(util.get_filename(self.name))

    def test_synced_text_and_timing_survive_a_cache_round_trip(self):
        fetched = util.get_lyrics_data(self.name)
        self.assertEqual(fetched.lines, ['First line', 'Second line'])
        self.assertEqual(fetched.timestamps, [1, 5])
        self.assertEqual(util.get_lyrics_data(self.name), fetched)
        self.get.assert_called_once()

    def test_text_lookup_also_preserves_fetched_timing(self):
        lines = util.get_lyrics(self.name)
        data = util.get_lyrics_data(self.name)
        self.assertEqual(data.lines, lines)
        self.assertEqual(data.timestamps, [1, 5])
        self.get.assert_called_once()

    def test_old_matching_plain_cache_gains_timing_without_changing_text(self):
        self.path.write_text('First line\n\nSecond line\n')
        before = self.path.read_bytes()
        data = util.get_lyrics_data(self.name)
        self.assertEqual(data.timestamps, [1, None, 5])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(util.get_lyrics_data(self.name), data)
        self.get.assert_called_once()

    def test_unrelated_old_cache_is_preserved_and_not_queried_repeatedly(self):
        self.path.write_text('My manually entered lyrics\n')
        data = util.get_lyrics_data(self.name)
        self.assertEqual(data.lines, ['My manually entered lyrics'])
        self.assertEqual(data.timestamps, [])
        util.get_lyrics_data(self.name)
        self.get.assert_called_once()

    def test_edited_cache_disables_stale_timing_without_overwriting_edits(self):
        util.get_lyrics_data(self.name)
        self.path.write_text('Edited first line\nSecond line\n')
        data = util.get_lyrics_data(self.name)
        self.assertEqual(data.lines[0], 'Edited first line')
        self.assertEqual(data.timestamps, [])
        self.get.assert_called_once()

    def test_network_failure_during_cache_upgrade_keeps_cached_text(self):
        self.path.write_text('My cached lyrics\n')
        self.get.side_effect = requests.Timeout('offline')
        data = util.get_lyrics_data(self.name)
        self.assertEqual(data.lines, ['My cached lyrics'])
        self.assertFalse(Path(str(self.path) + '.json').exists())

    def test_corrupt_timing_cache_leaves_manual_text_usable(self):
        self.path.write_text('First line\nSecond line\n')
        Path(str(self.path) + '.json').write_text('{broken')
        data = util.get_lyrics_data(self.name)
        self.assertEqual(data.lines, ['First line', 'Second line'])
        self.assertEqual(data.timestamps, [])
        self.get.assert_not_called()

    def test_delete_removes_text_and_timing_together(self):
        util.get_lyrics_data(self.name)
        self.assertTrue(util.delete_lyrics(self.name))
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])
        self.assertFalse(util.delete_lyrics(self.name))


class TrackTimingTests(unittest.TestCase):
    def make_track(self):
        track = Track()
        with patch.object(util, 'get_lyrics_data', return_value=LyricsData(
                ['First long line', 'Second line'], [1, 5])):
            track.get_lyrics()
        return track

    def test_wrapping_and_resize_keep_original_line_mapping(self):
        track = self.make_track()
        track.get_text(wrap=True, width=5)
        self.assertEqual(track.line_rows, [0, 3])
        self.assertEqual(list(track.rows_for_line(track.line_at_position(5))), [3, 4, 5])
        track.get_text(wrap=True, width=40)
        self.assertEqual(track.line_rows, [0, 1])
        self.assertEqual(list(track.rows_for_line(track.line_at_position(5))), [1])

    def test_position_lookup_handles_seeking_in_both_directions(self):
        track = self.make_track()
        self.assertIsNone(track.line_at_position(0))
        self.assertIsNone(track.line_at_position(None))
        self.assertEqual(track.line_at_position(20), 1)
        self.assertEqual(track.line_at_position(2), 0)

    def test_untimed_next_track_clears_previous_timestamps(self):
        track = self.make_track()
        with patch.object(util, 'get_lyrics_data', return_value=LyricsData(['Plain'])):
            track.get_lyrics()
        self.assertFalse(track.has_timing)
        self.assertIsNone(track.line_at_position(20))


class PlayerPositionTests(unittest.TestCase):
    def setUp(self):
        with patch.object(Player, 'update', return_value=False):
            self.player = Player('vlc', False, ['localhost', 6600, ''])
        self.player.running = True
        self.player.track.update('Artist', 'Song', '', '/song')

    def test_mpris_microseconds_are_converted_to_seconds(self):
        self.player.player_interface = Mock()
        self.player.player_interface.Get.return_value = 1250000
        self.assertEqual(self.player.read_position(), 1.25)

    def test_mpris_pause_and_seeks_use_reported_position(self):
        position = [5]
        def get_property(interface, name, **kwargs):
            if name == 'Metadata':
                return {'xesam:title': 'Song', 'xesam:artist': ['Artist'],
                        'mpris:trackid': '/song'}
            return position[0] * 1000000
        self.player.player_interface = Mock()
        self.player.player_interface.Get.side_effect = get_property
        for seconds in (5, 5, 20, 2):
            position[0] = seconds
            self.assertFalse(self.player.update())
            self.assertEqual(self.player.position, seconds)

    def test_missing_position_does_not_make_the_player_unavailable(self):
        def get_property(interface, name, **kwargs):
            if name == 'Metadata':
                return {'xesam:title': 'Song', 'xesam:artist': ['Artist'],
                        'mpris:trackid': '/song'}
            raise RuntimeError('Position unsupported')
        self.player.player_interface = Mock()
        self.player.player_interface.Get.side_effect = get_property
        self.player.update()
        self.assertTrue(self.player.running)
        self.assertIsNone(self.player.position)

    def test_invalid_positions_are_unavailable(self):
        for position in (None, -1, float('nan'), float('inf'), 'unknown'):
            self.assertIsNone(Player.position_seconds(position))

    def test_mpd_reuses_connection_and_keeps_paused_lyrics(self):
        client = Mock()
        client.currentsong.return_value = {'artist': 'Artist', 'title': 'Song', 'id': '/song'}
        client.status.side_effect = [
            {'state': 'play', 'elapsed': '5.25'},
            {'state': 'pause', 'elapsed': '5.25'},
            {'state': 'play', 'elapsed': '20.5'},
            {'state': 'play', 'elapsed': '2'},
        ]
        self.player.player_name = 'mpd'
        self.player.mpd_enabled = True
        with patch.object(player_module, 'mpd', return_value=client, create=True):
            for expected in (5.25, 5.25, 20.5, 2):
                self.player.update()
                self.assertEqual(self.player.position, expected)
                self.assertTrue(self.player.running)
        client.connect.assert_called_once_with('localhost', 6600)
        self.player.close()
        client.disconnect.assert_called_once()

    def test_mpd_disconnect_clears_stale_position(self):
        client = Mock()
        client.status.side_effect = RuntimeError('Disconnected')
        self.player._mpd_client = client
        self.player.position = 40
        self.player.mpd_active()
        self.assertIsNone(self.player.position)
        self.assertIsNone(self.player._mpd_client)
        self.assertFalse(self.player.running)


class FollowTests(unittest.TestCase):
    def setUp(self):
        track = Track()
        with patch.object(util, 'get_lyrics_data', return_value=LyricsData(
                [f'Line {i}' for i in range(12)], [5 + 5 * i for i in range(12)])):
            track.get_lyrics()
        track.get_text()
        self.window = Window.__new__(Window)
        self.window.player = Mock(track=track, position=45, running=True)
        self.window.height = 10
        self.window.width = 40
        self.window.timeout = 1500
        self.window.autoscroll_enabled = True
        self.window.autoscroll_suspended = False
        self.window._highlight_rows = ()
        self.window.current_pos = 0
        self.window.scroll_pad = Mock()
        self.window.stdscr = Mock()

    def test_follow_and_seek_respect_screen_bounds(self):
        window = self.window
        window.follow_playback()
        self.assertEqual(window.current_pos, 7)
        window.player.position = 15
        window.follow_playback()
        self.assertEqual(window.current_pos, 1)
        window.player.position = 0
        window.follow_playback()
        self.assertEqual(window.current_pos, 0)

    def test_paused_position_does_not_drift(self):
        window = self.window
        window.follow_playback()
        window.follow_playback()
        self.assertEqual(window.current_pos, 7)
        self.assertEqual(window.scroll_pad.chgat.call_count, 1)

    def test_manual_scroll_stays_put_until_resumed(self):
        window = self.window
        window.follow_playback()
        window.scroll_up()
        self.assertTrue(window.autoscroll_suspended)
        self.assertEqual(window.current_pos, 6)
        window.player.position = 55
        window.follow_playback()
        self.assertEqual(window.current_pos, 6)
        window.toggle_autoscroll()
        window.follow_playback()
        self.assertFalse(window.autoscroll_suspended)
        self.assertEqual(window.current_pos, 7)

    def test_plain_lyrics_and_missing_position_keep_manual_mode(self):
        window = self.window
        window.player.position = None
        window.follow_playback()
        self.assertEqual(window.current_pos, 0)
        self.assertEqual(window.autoscroll_status(), 'no position')
        self.assertEqual(window.poll_interval(), 1500)
        with patch.object(util, 'get_lyrics_data', return_value=LyricsData(['Plain'])):
            window.player.track.get_lyrics()
        self.assertEqual(window.autoscroll_status(), 'no timing')

    def test_toggle_disables_follow_and_highlighting(self):
        window = self.window
        window.follow_playback()
        window.toggle_autoscroll()
        window.player.position = 10
        window.follow_playback()
        self.assertEqual(window.current_pos, 7)
        self.assertEqual(window._highlight_rows, ())
        self.assertEqual(window.autoscroll_status(), 'off')

    def test_resize_clamps_a_manual_position_after_unwrapping(self):
        window = self.window
        window.player.track.get_text(wrap=True, width=3)
        window.current_pos = window.player.track.length - 1
        window.autoscroll_suspended = True
        window.text_padding = 5
        window.update_track()
        self.assertLess(window.current_pos, window.player.track.length)
        self.assertTrue(window.autoscroll_suspended)

    def test_player_polling_is_not_starved_by_keyboard_input(self):
        window = self.window
        window.keys = Mock(binds={'quit': ord('q')})
        window.stdscr.getch.side_effect = [ord('j'), ord('j'), ord('q')]
        window.stdscr.getmaxyx.return_value = (10, 40)
        window.player.update.return_value = False
        window.set_titlebar = Mock()
        window.set_statusbar = Mock()
        window.pad_offset = 2
        with patch('lyrics.window.time.monotonic', side_effect=[0, 0, 0.3, 0.3, 0.6, 0.6]):
            window.main()
        self.assertEqual(window.player.update.call_count, 3)

    def test_old_config_gets_autoscroll_defaults_without_rewriting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'lyrics.cfg'
            old = '[OPTIONS]\ninterval=1500\n[BINDINGS]\nquit=q\n'
            path.write_text(old)
            self.assertTrue(Config('OPTIONS', path).getboolean('autoscroll', fallback=True))
            self.assertEqual(Config('BINDINGS', path)['autoscrolltoggle'], ord('s'))
            self.assertEqual(path.read_text(), old)


if __name__ == '__main__':
    unittest.main()
