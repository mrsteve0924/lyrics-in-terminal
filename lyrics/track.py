#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from lyrics import util
from bisect import bisect_right


class Track:
    def __init__(self,
                 artist='',
                 title='',
                 align=1,
                 width=0):

        self.title = title
        self.artist = artist
        self.alignment = align
        self.width = width
        self.length = 0
        self.lyrics = []
        self.timestamps = []
        self.line_rows = []
        self._timed_lines = []
        self._times = []
        self.album = None
        self.trackid = None

    def __str__(self):
        ''' trackname in format "{artist} - {title}"
        '''
        return self.artist + ' - ' + self.title

    @property
    def track_name(self):
        ''' returns trackname in format "{artist} - {title}"
        '''
        return self.artist + ' - ' + self.title

    def reset_width(self):
        ''' reset track width (when track/lyrics is changed)
        '''
        self.width = len(max(self.lyrics, key=len))

    def track_info(self, width):
        ''' returns properly formated (3 lined, title, artist, album) track info for 
            title 
        '''
        trackinfo = util.align([self.title, self.artist, self.album], width, self.alignment)
        
        offset = self.alignment%2
        padding = ' ' * offset
        trackinfo = [padding + t + ' ' * (width - len(t) - offset) for t in trackinfo]

        return trackinfo

    def update(self, artist, title, album, trackid):
        ''' update currently playing track info, (change track)
        '''
        self.artist = artist
        self.title = title
        self.album = album
        self.trackid = trackid
        # self.art_url = art_url
        # self.get_lyrics()

    def get_lyrics(self, cache=True):
        '''Fetch lyrics from LRCLIB or the local cache.'''
        data = util.get_lyrics_data(
            self.track_name, cache=cache,
            artist=self.artist, title=self.title)
        self.lyrics = data.lines
        self.timestamps = data.timestamps
        self._timed_lines = [(stamp, index) for index, stamp in enumerate(self.timestamps)
                             if stamp is not None]
        self._times = [stamp for stamp, _ in self._timed_lines]
        self.line_rows = list(range(len(self.lyrics)))
        self.width = len(max(self.lyrics, key=len))
        self.length = len(self.lyrics)

    @property
    def has_timing(self):
        return bool(self._timed_lines)

    def line_at_position(self, seconds):
        if seconds is None or not self._times:
            return None
        index = bisect_right(self._times, seconds) - 1
        return self._timed_lines[index][1] if index >= 0 else None

    def rows_for_line(self, line):
        if line is None:
            return range(0)
        start = self.line_rows[line]
        end = self.line_rows[line + 1] if line + 1 < len(self.line_rows) else self.length
        return range(start, end)

    def get_text(self, wrap=False, width=0):
        ''' returns lyrics text seperated by '\\n'
        '''
        lyrics = []
        self.line_rows = []
        for line in self.lyrics:
            self.line_rows.append(len(lyrics))
            lyrics.extend(util.wrap_text([line], width) if wrap else [line])

        self.width = len(max(lyrics, key=len))
        self.length = len(lyrics)

        lyrics = util.align(lyrics, self.width, self.alignment)

        return '\n'.join(line for line in lyrics)
    
    def edit_lyrics(self):
        ''' open lyrics file in text editor present in CONFIG path
        '''
        util.edit_lyrics(self.track_name)


    def delete_lyrics(self):
        ''' delete lyrics file
        '''
        return util.delete_lyrics(self.track_name)
