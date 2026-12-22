#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from typing import List
from textwrap import wrap
from lyrics import CACHE_PATH, __version__
from lyrics.sync import LyricsData, parse_lrc, align_timing, valid_timestamps

from subprocess import run
import os
import json
import tempfile
import re
import requests
import random
import time


EDITOR = os.environ.get('EDITOR', 'nano')
initial_text = b"Add lyrics here!"     # placeholder text for lyrics file
LRCLIB_URL = 'https://lrclib.net/api/get'
LRCLIB_HEADER = {
    'User-Agent': f'lyrics-in-terminal/{__version__} '
                  '(https://github.com/Jugran/lyrics-in-terminal)'
}
_lrclib_retry_at = 0


def get_lrclib_data(artist, title):
    '''Fetch lyric text and line timestamps directly from LRCLIB.'''
    global _lrclib_retry_at

    if not artist.strip() or not title.strip():
        return None

    remaining = _lrclib_retry_at - time.monotonic()
    if remaining > 0:
        raise requests.RequestException(
            f'Please retry in {int(remaining) + 1} seconds')

    response = requests.get(
        LRCLIB_URL,
        params={'artist_name': artist.strip(), 'track_name': title.strip()},
        headers=LRCLIB_HEADER, timeout=10)
    if response.status_code == 404:
        return None
    if response.status_code in (429, 503):
        try:
            delay = max(1, float(response.headers.get('Retry-After', '60')))
        except ValueError:
            delay = 60
        _lrclib_retry_at = time.monotonic() + delay + random.uniform(0, delay * 0.1)
    response.raise_for_status()
    record = response.json()
    if not isinstance(record, dict):
        raise ValueError('Unexpected API response')

    if record.get('instrumental') is True:
        return LyricsData(['Instrumental track (no lyrics).'])

    synchronized = parse_lrc(record.get('syncedLyrics'))
    if synchronized.lines:
        return synchronized
    text = record.get('plainLyrics')
    if not isinstance(text, str) or not text.strip():
        return None
    return LyricsData(text.strip().splitlines())


def get_lrclib_lyrics(artist, title):
    '''Fetch lyric text without exposing timing metadata to callers.'''
    data = get_lrclib_data(artist, title)
    return data.lines if data is not None else None


def get_filename(track_name):
    '''returns name of cache file name from track name with correct format
    '''
    # removing text in brackets [] ()
    filename = re.sub(r'(\[.*\].*)|(\(.*\).*)', '', track_name).strip()
    filename = re.sub(r'\s|\/|\\|\.', '', filename)
    return os.path.join(CACHE_PATH, filename)


def read_timing_cache(filepath, lines):
    try:
        with open(filepath + '.json', encoding='utf-8') as file:
            record = json.load(file)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return LyricsData(lines)
    if (isinstance(record, dict) and record.get('version') == 1 and
            record.get('lines') == lines and
            valid_timestamps(record.get('timestamps'), lines)):
        return LyricsData(lines, record['timestamps'])
    # Changed text is authoritative: never apply old timing to manual edits.
    return LyricsData(lines)


def write_timing_cache(filepath, data):
    try:
        with open(filepath + '.json', 'w', encoding='utf-8') as file:
            json.dump({'version': 1, 'lines': data.lines, 'timestamps': data.timestamps},
                      file, ensure_ascii=False)
    except OSError:
        # A read-only cache must not prevent displaying usable lyric text.
        pass


def get_lyrics_data(track_name, cache=True, *, artist=None, title=None,
                    with_timing=True):
    '''Fetch lyrics, preserving cached/manual text and validated line timing.'''
    filepath = get_filename(track_name)
    os.makedirs(CACHE_PATH, exist_ok=True)
    cached_lines = None
    if os.path.isfile(filepath) and cache:
        with open(filepath, encoding='utf-8') as file:
            lines = file.read().splitlines()
        if any(line.strip() for line in lines):
            if not with_timing:
                return LyricsData(lines)
            saved = read_timing_cache(filepath, lines)
            if saved is not None:
                return saved
            cached_lines = lines

    parsed_artist, separator, parsed_title = track_name.partition(' - ')
    if artist is None:
        artist = parsed_artist if separator else ''
    if title is None:
        title = parsed_title if separator else track_name
    try:
        data = get_lrclib_data(artist, title)
    except (requests.RequestException, ValueError) as exc:
        if cached_lines is not None:
            return LyricsData(cached_lines)
        return LyricsData([f'LRCLIB request failed: {exc}'])

    if cached_lines is not None:
        # Upgrade timing once when possible; never overwrite existing text.
        data = align_timing(cached_lines, data) if data else LyricsData(cached_lines)
        write_timing_cache(filepath, data)
        return data

    if data is None:
        return LyricsData(['lyrics not found! :( for', track_name])
    with open(filepath, 'w', encoding='utf-8') as file:
        file.write('\n'.join(data.lines) + '\n')
    write_timing_cache(filepath, data)
    return data


def get_lyrics(track_name: str, cache: bool = True,
               *, artist=None, title=None) -> List[str]:
    '''Return lyric text while keeping the existing text-only API.'''
    return get_lyrics_data(track_name, cache, artist=artist, title=title,
                           with_timing=False).lines


def edit_lyrics(track_name):
    ''' opens local lyrics file in $EDITOR to edit
        if $EDITOR is not set, defaults to nano

        if local lyrics file does not exists, 
        then opens temp file
    '''
    filepath = get_filename(track_name)

    if os.path.isfile(filepath):
        # lyrics exist
        # open text file
        run([EDITOR, filepath], check=True)
    else:
        # open temp file
        with tempfile.NamedTemporaryFile(prefix=track_name, suffix=".tmp") as tf:
            tf.write(initial_text)
            tf.flush()
            run([EDITOR, tf.name])
            tf.seek(0)
            edited_lyrics = tf.read().decode('utf-8')
        # save temp file as lyrics cache
        with open(filepath, 'w') as file:
            file.writelines(edited_lyrics)


def delete_lyrics(track_name):
    ''' deletes local lyrics cache file
        returns -> bool | whether the delete operation occured or not
    '''
    filepath = get_filename(track_name)

    deleted = False
    for cache_file in (filepath, filepath + '.json'):
        try:
            os.remove(cache_file)
            deleted = True
        except FileNotFoundError:
            pass
    return deleted


def align(lines, width, alignment=1):
    ''' returns list of strings with text alignment

        lines -> list of strings to align
        width -> width of viewport
        alignment -> integer [1 ,0 , n]

        0 = center alignment
        1 = left alignment (default)
        n = right alignment
    '''
    if alignment == 1:
        return lines
    elif alignment == 0:
        return [line.center(width) for line in lines]
    else:
        return [line.rjust(width - 1) for line in lines]


def wrap_text(text, width):
    ''' returns list of strings wrapped accross viewport

        text -> list of strings to wrap
        width -> width of viewport to fit text in
    '''
    lines = []
    for line in text:
        if len(line) > width:
            line = wrap(line, width=width)
        if isinstance(line, list):
            lines += line
        else:
            lines.append(line)

    return lines
