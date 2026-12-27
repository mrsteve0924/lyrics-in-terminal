#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from lyrics.track import Track

import dbus
import re
import math

MPD_ENABLED = False

try:
    # making mpd an optional dependency
    from mpd import MPDClient as mpd
    MPD_ENABLED = True
except ImportError:
    pass


class Player:
    def __init__(self, name, autoswitch, mpd_connect, **kwargs):
        self.player_name = name

        self.autoswitch = autoswitch

        self.running = False
        self.position = None
        self._mpd_client = None
        self.track = Track(**kwargs)

        self.player_interface = None
        self.mpd_host = mpd_connect[0] or '127.0.0.1'
        self.mpd_port = mpd_connect[1] or 6600
        self.mpd_pass = mpd_connect[2] or ''

        self.mpd_enabled = MPD_ENABLED
        self.update()

    def check_playing(self):
        ''' checks playing status of current player
        '''

        if self.player_interface:
            status = self.player_interface.Get(
                'org.mpris.MediaPlayer2.Player', 'PlaybackStatus')
            self.running = (status == 'Playing')

    def get_players(self):
        '''Discover responsive players, including paused and stopped players.'''
        players = {}
        try:
            bus = dbus.SessionBus()
            services = bus.list_names()
        except Exception:
            services = []

        for service in services:
            if not service.startswith('org.mpris.MediaPlayer2.'):
                continue
            try:
                obj = bus.get_object(service, '/org/mpris/MediaPlayer2')
                interface = dbus.Interface(obj, 'org.freedesktop.DBus.Properties')
                interface.Get('org.mpris.MediaPlayer2.Player',
                              'PlaybackStatus', timeout=1)
            except Exception:
                # A player may disappear while discovery is in progress.
                continue
            players[str(service).split('MediaPlayer2.', 1)[1]] = interface

        if self.mpd_enabled:
            try:
                self.connect_mpd().status()
            except Exception:
                self.close()
            else:
                players['mpd'] = None

        return sorted(players.items())

    def cycle_player(self):
        '''Select the next available player and keep it selected until changed.'''
        players = self.get_players()
        if not players:
            return False
        names = [name for name, _ in players]
        index = names.index(self.player_name) if self.player_name in names else -1
        self.player_name, self.player_interface = players[(index + 1) % len(players)]
        self.autoswitch = False
        self.running = self.player_interface is not None
        self.position = None

        # Do not carry lyrics or timing between players with identical track IDs.
        self.track = Track(align=self.track.alignment)
        self.track.lyrics = ['Waiting for track information.']
        self.track.length = 1
        self.track.width = len(self.track.lyrics[0])
        self.update()
        return True

    def get_active_player(self):
        ''' returns name of playing media source/player
        '''

        session_bus = dbus.SessionBus()
        for service in session_bus.list_names():
            if re.findall(r'org.mpris.MediaPlayer2|plasma-browser-integration', service, re.IGNORECASE):
                obj = session_bus.get_object(
                    service, '/org/mpris/MediaPlayer2')
                interface = dbus.Interface(
                    obj, 'org.freedesktop.DBus.Properties')
                status = interface.Get(
                    'org.mpris.MediaPlayer2.Player', 'PlaybackStatus')

                if status == 'Playing':
                    self.player_name = service.split('MediaPlayer2.')[-1]
                    self.player_interface = interface
                    self.running = True
                    return

    @staticmethod
    def position_seconds(value, scale=1):
        try:
            position = float(value) / scale
        except (TypeError, ValueError, OverflowError):
            return None
        return position if math.isfinite(position) and position >= 0 else None

    def read_position(self):
        '''Read MPRIS microseconds; unsupported positions leave manual scrolling.'''
        try:
            value = self.player_interface.Get(
                'org.mpris.MediaPlayer2.Player', 'Position', timeout=1)
        except Exception:
            return None
        return self.position_seconds(value, 1000000)

    def close(self):
        client, self._mpd_client = self._mpd_client, None
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
            try:
                client.disconnect()
            except Exception:
                pass

    def connect_mpd(self):
        if self._mpd_client is None:
            self._mpd_client = mpd()
            self._mpd_client.timeout = 2
            self._mpd_client.connect(self.mpd_host, self.mpd_port)
            if self.mpd_pass:
                self._mpd_client.password(self.mpd_pass)
        return self._mpd_client

    def mpd_active(self):
        '''Keep one MPD connection and sample elapsed time, including pauses.'''
        try:
            self.connect_mpd()
            status = self._mpd_client.status()
            if status.get('state') not in ('play', 'pause'):
                self.running = False
                self.position = None
                return False

            currentsong = self._mpd_client.currentsong()
            title = currentsong.get('title', '')
            artist = currentsong.get('artist', '')
            artist = artist[0] if isinstance(artist, list) else artist
            album = currentsong.get('album', '')
            trackid = currentsong.get('id', currentsong.get('file', title))
            self.player_name = 'mpd'
            self.running = True
            elapsed = status.get('elapsed', status.get('time', '').split(':')[0])
            self.position = self.position_seconds(elapsed)
            if (self.track.trackid != trackid or self.track.title != title or
                    self.track.artist != artist):
                self.track.update(artist, title, album, trackid)
                self.refresh()
                return True
        except Exception:
            self.close()
            self.running = False
            self.position = None
        return False

    def get_bus(self):
        ''' gets dbus session bus and player interface
        '''

        try:
            if self.autoswitch:
                self.get_active_player()
            else:
                session_bus = dbus.SessionBus()
                player_bus = session_bus.get_object(
                    f'org.mpris.MediaPlayer2.{self.player_name}', '/org/mpris/MediaPlayer2')
                self.player_interface = dbus.Interface(
                    player_bus, 'org.freedesktop.DBus.Properties')
                self.running = True

        except dbus.exceptions.DBusException:
            self.running = False
            self.player_interface = None

    def update(self):
        ''' checks if player or track have changed or not
        '''

        self.position = None
        if self.player_name == 'mpd' and not self.autoswitch and self.mpd_enabled:
            return self.mpd_active()

        try:
            if self.autoswitch:
                self.check_playing()

            if not self.running:
                self.get_bus()

            metadata = self.player_interface.Get(
                "org.mpris.MediaPlayer2.Player", "Metadata")
            self.running = True
            self.position = self.read_position()
        except Exception as e:
            self.running = False
            self.player_interface = None

        if self.running:
            try:
                title = metadata['xesam:title']
                if title.strip() == '':
                    # if Title is empty, don't update
                    return False

                artist = ''
                if 'xesam:artist' in metadata:
                    artist = metadata['xesam:artist']
                artist = artist[0] if isinstance(artist, list) else artist

                if re.search('chromium|plasma', self.player_name) and '-' in title:
                    # in case of artist in the title
                    artist, title, *_ = title.split('-')

                title = title.strip()
                artist = artist.strip()

                album = metadata.get('xesam:album')
                album = '' if album is None else album
                # arturl = metadata['mpris:artUrl']
                trackid = metadata.get('mpris:trackid')
                trackid = title if trackid is None else trackid
            except (IndexError, KeyError) as e:
                self.running = False
                return False

            if trackid.find('spotify:ad') != -1:
                self.running = False
            elif (self.track.trackid != trackid or self.track.title != title or
                  self.track.artist != artist):
                # update track
                self.track.update(artist, title, album, trackid)
                self.refresh()
                return True

        elif self.mpd_enabled and self.autoswitch:
            return self.mpd_active()

        return False

    def refresh(self, cache=True):
        '''Fetch lyrics again, optionally bypassing the local cache.'''
        self.track.get_lyrics(cache=cache)
