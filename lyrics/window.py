#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from lyrics.player import Player
from lyrics.config import Config
from lyrics import __version__

import curses
import time


class Key:
	def __init__(self):
		self.binds = Config('BINDINGS')

	def input(self, window, key):
		# Player selection must also work while the current player is unavailable.
		if key == self.binds['cycle-player']:
			window.cycle_player()
			return
		if key == self.binds['autoswitchtoggle']:
			window.player.autoswitch = not window.player.autoswitch
			if window.player.autoswitch:
				window.player.running = False
				window.player.player_interface = None
			return
		if key == self.binds['help']:
			window.stdscr.erase()
			HelpPage(self.binds)
			window.height, window.width = window.stdscr.getmaxyx()
			return
		if not window.player.running:
			return
		if key == curses.KEY_RESIZE:
			window.update_track()
		elif key == self.binds['down']:
			window.scroll_down()
		elif key == self.binds['step-down']:
			window.scroll_down(self.binds['step-size'])
			window.stdscr.erase()
		elif key == self.binds['up']:
			window.scroll_up()
		elif key == self.binds['step-up']:
			window.scroll_up(self.binds['step-size'])
			window.stdscr.erase()

		# keys to change alignment
		elif key == self.binds['left']:
			window.player.track.alignment=1
			window.player.track.reset_width()
			window.update_track()
		elif key == self.binds['center']:
			window.player.track.alignment=0
			window.player.track.reset_width()
			window.update_track()
		elif key == self.binds['right']:
			window.player.track.alignment=2
			window.player.track.reset_width()
			window.update_track()

		elif key == self.binds['delete']:
			if window.player.track.delete_lyrics():
				window.stdscr.addstr(window.height - 1, 1,
							' Deleted ', curses.A_REVERSE)
		elif key == self.binds['edit']:
			window.autoscroll_suspended = True
			curses.endwin()
			window.player.track.edit_lyrics()
			window.stdscr = curses.initscr()
			window.current_pos = 0
			window.player.refresh(cache=True)
			window.update_track()
		elif key == self.binds['find']:
			window.find()

		elif key == self.binds['autoscrolltoggle']:
			window.toggle_autoscroll()

class HelpPage:
	def __init__(self, keybinds):
		self.keybinds = keybinds
		self.options = Config('OPTIONS')

		self.win = curses.initscr()
		self.win.box()
		self.add_text()
		self.main()

	def add_config(self, i, j, config, _keys):
		# invert keys
		for k, v in config.items():
			# set representable strings to ascii values
			if v in _keys.keys():
				v = _keys[v]
			elif k not in ['step-size', 'interval', 'mpd_port']:
				if isinstance(v, int):
					v = chr(v) # character values
			self.win.addstr(i, j, f'{k:18} {v}')
			# self.win.addstr(i, j, f'{k} \t {v}')
			i += 1
		return i

	def add_text(self):
		self.win.refresh()

		h, w = self.win.getmaxyx()
		self.win.addstr(2, 3, f"{'v' + __version__:>{w-5}}")
		self.win.addstr(3, 3, 'Help Page', curses.A_BOLD | curses.A_UNDERLINE)
		self.win.addstr(h - 2, 3, f"{'Press any key to exit...':>{w-5}}")

		keys = {  curses.KEY_UP : '↑',
			curses.KEY_DOWN : '↓',
			curses.KEY_LEFT: '←',
			curses.KEY_RIGHT: '→',
			ord('\t'): 'Tab',
		}
		# keybinds
		i, j = 6, 3
		self.win.addstr(i, j, 'Keybindings', curses.A_UNDERLINE)
		i += 2
		i = self.add_config(i, j, self.keybinds, keys)
		# options
		if w // 2 >= 30:
			i, j = 6, w // 2 
		else:
			i += 2

		self.win.addstr(i, j, 'Default Options', curses.A_UNDERLINE)
		i+= 2
		self.add_config(i, j, self.options, keys)

	def main(self):
		# wait for key input to exit
		self.win.timeout(-1)
		self.win.getch()

		self.win.timeout(self.options['interval'])
		self.win.erase()


class Window:
	def __init__(self, stdscr, player, timeout):
		self.options = Config('OPTIONS')
		self.stdscr = stdscr
		self.height, self.width = stdscr.getmaxyx()
		self.player = player
		self.scroll_pad = curses.newpad(self.player.track.length + 2,
					self.player.track.width + 2)
		self.current_pos = 0
		self.pad_offset = 1
		self.text_padding = 5
		self.keys = Key()
		self.find_position = 0
		self.timeout = timeout
		self.autoscroll_enabled = self.options.getboolean('autoscroll', fallback=True)
		self.autoscroll_suspended = False
		self._highlight_rows = ()

		curses.use_default_colors()
		self.stdscr.timeout(self.poll_interval())
		self.set_up()

	def set_up(self):
		self.stdscr.clear()
		curses.curs_set(0)
		self.current_pos = 0
		
		if self.player.running:
			self.update_track()
			self.set_titlebar()
			self.stdscr.refresh()
			self.scroll_pad.refresh(self.current_pos, 0, 4, 
					self.pad_offset, self.height - 2, self.width - 1)
		else:
			self.stdscr.addstr(0, 1, f'{self.player.player_name} is not running!')
			self.stdscr.refresh()

	def set_titlebar(self):
		track_info = self.player.track.track_info(self.width - 1)
		# track_info -> ['title', 'artist', 'album'] - all algined
		self.stdscr.addstr(0, 1, track_info[0], curses.A_REVERSE)
		self.stdscr.addstr(1, 1, track_info[1], 
					curses.A_REVERSE | curses.A_BOLD | curses.A_DIM)
		self.stdscr.addstr(2, 1, track_info[2], curses.A_REVERSE)

	def set_statusbar(self):
		if self.options['statusbar'] == 'on':
			lines = self.player.track.length
			if self.current_pos < 0:
				self.current_pos = 0
			pct_progress = f' {min(100, round(self.current_pos * 100 / max(1, lines)) + 1)}% '
			mode = 'auto' if self.player.autoswitch else 'manual'
			status = (f' Player: {self.player.player_name} [{mode}] | '
			          f'Auto-scroll: {self.autoscroll_status()} ')
			available = max(0, self.width - len(pct_progress) - 2)
			self.stdscr.addnstr(self.height - 1, 1, status.ljust(available),
			                   available, curses.A_DIM)
			self.stdscr.insstr(self.height - 1, self.width - len(pct_progress), pct_progress, curses.A_DIM)

	def set_offset(self):
		if self.player.track.alignment == 0:
				# center align
			self.pad_offset = (self.width - self.player.track.width) // 2
		elif self.player.track.alignment == 1:
			self.pad_offset = 2
		else:
			self.pad_offset = (self.width - self.player.track.width)

	def cycle_player(self):
		if self.player.cycle_player():
			self.current_pos = 0
			self.autoscroll_suspended = False
			self.update_track()
	
	def scroll_down(self, step=1):
		self.autoscroll_suspended = True
		if self.current_pos < self.player.track.length - step:
			self.current_pos += step
		else:
			self.current_pos = self.player.track.length - 1
			self.stdscr.move(self.height - 1, 0)
			self.stdscr.clrtoeol()
			self.stdscr.addstr(self.height - 1, 1, 'END', curses.A_REVERSE)

	def scroll_up(self, step=1):
		self.autoscroll_suspended = True
		if self.current_pos > 0:
			if self.current_pos >= self.player.track.length - \
				(self.height * 0.5):
				self.stdscr.move(self.height - 1, 0)
				self.stdscr.clrtoeol()
			self.current_pos = max(0, self.current_pos - step)

	def find_check_keys(self, key=None, lines_map=[]):
		if key == self.keys.binds['find-next']:
			self.stdscr.addstr(self.height - 1, self.width - 3, 'n ')
			self.stdscr.clrtoeol()
			# reached end of matches, loop back to start
			if self.find_position + 1 >= len(lines_map):
				self.find_position = 0
			else:
				self.find_position += 1
			return True
		elif key == self.keys.binds['find-prev']:
			self.stdscr.addstr(self.height - 1, self.width - 3, 'p ')
			self.stdscr.clrtoeol()
			if self.find_position - 1 < 0:
				self.find_position = len(lines_map) - 1
			else:
				self.find_position -= 1
			return True
		# other keys for more accessibility
		elif key == self.keys.binds['down']:
			self.scroll_down()
		elif key == self.keys.binds['up']:
			self.scroll_up()
		elif key == self.keys.binds['step-down']:
			self.scroll_down(self.keys.binds['step-size'])
		elif key == self.keys.binds['step-up']:
			self.scroll_up(self.keys.binds['step-size'])
		elif key == self.keys.binds['find']:
			self.find()
		return False

	def find(self):
		self.autoscroll_suspended = True
		# wait for input
		self.stdscr.timeout(-1)
		prompt = ':'
		self.stdscr.move(self.height - 1, 0)
		self.stdscr.clrtoeol()
		self.stdscr.addstr(self.height - 1, self.pad_offset, prompt)
		self.set_statusbar()
		# show cursor and key presses during find
		curses.echo()
		curses.curs_set(1)

		# (y, x, input max length), case-insensitive
		find_string = self.stdscr.getstr(self.height - 1, len(prompt) + self.pad_offset, 100)
		find_string = find_string.decode(encoding="utf-8").strip()

		# hide cursor and key presses
		curses.curs_set(0)
		curses.noecho()

		if find_string:
			# use word wrap which covers both wrap/nowrap and ensures line count is accurate
			text = self.player.track.get_text(wrap=True, width=self.width - self.text_padding)
			lines = text.split('\n')

			# [0,9,10,14] list of lines that contain a match
			lines_map = []
			for line_num, line in enumerate(lines):
				# case-insensitive match
				if find_string.lower() in line.lower():
					lines_map.append(line_num)

			if len(lines_map) > 0:

				# continue search from current position
				for line in lines_map:
					# >= causes us to stay on the current line for a new search
					if line >= self.current_pos:
						self.find_position = lines_map.index(line)
						break
				# otherwise loop back to the start
				else:
					self.find_position = 0

				while True:
					# update current position based on where we are at in the find
					self.current_pos = lines_map[self.find_position]

					# duplicated from main() to manually refresh on find
					self.stdscr.clear()
					self.set_titlebar()
					self.stdscr.refresh()
					self.scroll_pad.refresh(self.current_pos, 0, 4, self.pad_offset, self.height - 2, self.width - 1)

					# find & status bar output
					find_string_output = f' {find_string} '
					find_count_output = f" {self.find_position + 1}/{len(lines_map)} "
					self.stdscr.addstr(self.height - 1, self.pad_offset, find_string_output, curses.A_REVERSE)
					self.stdscr.insstr(self.height - 1, self.pad_offset + len(find_string_output) + 1, find_count_output)
					# multiple matches, show next/prev
					if len(lines_map) > 1:
						help_output = f"[{chr(self.keys.binds['find-next'])}]=next, [{chr(self.keys.binds['find-prev'])}]=prev"
						self.stdscr.addstr(self.height - 1, self.pad_offset + len(find_string_output) + len(find_count_output) + 2, help_output)
					self.set_statusbar()

					# highlight found text
					line_text = lines[self.current_pos]
					# case-insensitive, [4, 5, 21]
					found_index_list = [i for i in range(len(line_text)) if line_text.lower().startswith(find_string.lower(), i)]
					# loop over each character in the line, highlight found strings
					highlight_end = -1
					for cpos, char in enumerate(line_text):
						attr = curses.A_NORMAL
						# start of found string
						if cpos in found_index_list:
							highlight_end = cpos + len(find_string)
							attr = curses.A_REVERSE
						# inside string
						elif highlight_end > cpos:
							attr = curses.A_REVERSE
						self.stdscr.addch(4, self.pad_offset + cpos, char, attr)

					# after finding a match in a line, stop, wait for input
					self.stdscr.timeout(10000)
					key = self.stdscr.getch()
					result = self.find_check_keys(key, lines_map)
					if not result:
						break

			else:
				output = ' not found '
				self.stdscr.insstr(self.height - 1, self.pad_offset + len(prompt) + len(find_string) + 2, output, curses.A_REVERSE)
				self.set_statusbar()
				# timeout or key press
				self.stdscr.timeout(5000)
				key = self.stdscr.getch()
				self.find_check_keys(key, lines_map)

		# clear search line
		self.stdscr.clear()
		self.stdscr.timeout(self.timeout)

	def update_track(self):
		self.stdscr.clear()
		self.scroll_pad.clear()

		self._highlight_rows = ()
		text = self.player.track.get_text(wrap=True,
				width=max(1, self.width - self.text_padding))
		self.current_pos = min(max(0, self.current_pos), self.player.track.length - 1)

		pad_height = max(self.height, self.player.track.length) + 2
		pad_width = max(self.width, self.player.track.width) + 2

		self.scroll_pad.resize(pad_height, pad_width)
		self.scroll_pad.addstr(text)
		self.set_offset()


	def poll_interval(self):
		interval = max(1, self.timeout)
		if (self.autoscroll_enabled and self.player.track.has_timing and
				self.player.position is not None):
			return min(interval, 250)
		return interval

	def autoscroll_status(self):
		if not self.autoscroll_enabled:
			return 'off'
		if not self.player.track.has_timing:
			return 'no timing'
		if self.player.position is None:
			return 'no position'
		return 'manual' if self.autoscroll_suspended else 'on'

	def toggle_autoscroll(self):
		if self.autoscroll_enabled and self.autoscroll_suspended:
			self.autoscroll_suspended = False
		else:
			self.autoscroll_enabled = not self.autoscroll_enabled
			self.autoscroll_suspended = False

	def follow_playback(self):
		track = self.player.track
		position = self.player.position
		line = track.line_at_position(position) if self.autoscroll_enabled else None
		rows = tuple(track.rows_for_line(line))
		if rows != self._highlight_rows:
			for row in self._highlight_rows:
				self.scroll_pad.chgat(row, 0, -1, curses.A_NORMAL)
			for row in rows:
				self.scroll_pad.chgat(row, 0, -1, curses.A_REVERSE)
			self._highlight_rows = rows
		if (not self.autoscroll_enabled or self.autoscroll_suspended or
				not track.has_timing or position is None):
			return
		visible = max(1, self.height - 5)
		row = track.line_rows[line] if line is not None else 0
		self.current_pos = min(max(0, row - visible // 3),
							max(0, track.length - visible))


	def main(self):
		key = ''
		next_poll = 0
		while key != self.keys.binds['quit']:
			self.stdscr.timeout(self.poll_interval())
			key = self.stdscr.getch()
			self.height, self.width = self.stdscr.getmaxyx()
			now = time.monotonic()
			if now >= next_poll:
				if self.player.update():
					self.current_pos = 0
					self.autoscroll_suspended = False
					self.update_track()
				next_poll = time.monotonic() + self.poll_interval() / 1000

			self.keys.input(self, key)
			if self.player.running:
				self.follow_playback()
				self.set_titlebar()
				self.set_statusbar()
				self.stdscr.refresh()
				self.scroll_pad.refresh(self.current_pos, 0, 4,
									self.pad_offset, self.height - 2, self.width - 1)
			else:
				self.stdscr.clear()
				message = f'{self.player.player_name} player is not running. Press Tab to choose a player.'
				self.stdscr.addnstr(0, 1, message, max(0, self.width - 2))
				self.set_statusbar()
				self.stdscr.refresh()
