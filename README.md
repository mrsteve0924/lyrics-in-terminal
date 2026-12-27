# Lyrics-In-Terminal
[![GitHub release](https://img.shields.io/github/release/Jugran/lyrics-in-terminal/all.svg)](https://github.com/Jugran/lyrics-in-terminal/releases)
[![GitHub license](https://img.shields.io/github/license/Jugran/lyrics-in-terminal.svg)](https://github.com/Jugran/lyrics-in-terminal/blob/master/LICENSE)
[![PyPI version shields.io](https://img.shields.io/pypi/v/lyrics-in-terminal.svg)](https://pypi.python.org/pypi/lyrics-in-terminal/)
[![Downloads](https://pepy.tech/badge/lyrics-in-terminal)](https://pepy.tech/project/lyrics-in-terminal)
[![Downloads](https://pepy.tech/badge/lyrics-in-terminal/month)](https://pepy.tech/project/lyrics-in-terminal)

Shows lyrics of songs from your favourite music player in terminal.

## Lyrics

Lyrics are fetched directly from [LRCLIB](https://lrclib.net), using its public
API without an API key. LRCLIB is the only online provider; source selection and
source cycling have been removed. Existing `source` options and `cycle-source`
bindings in personal configuration files are ignored and may be deleted.

Cached lyrics and manual editing are still supported. Empty cache files are
ignored, requests have a ten-second timeout, and failures are not cached.

Fetch lyrics for a specific track with:

```sh
python -m lyrics.lyrics_in_terminal -t "The Beatles" "Hey Jude"
```

Coverage depends on the song and the artist/title metadata. Instrumental records
are displayed as such.

## Switching players

Press `Tab` to cycle through available players, including paused players. The
status bar shows the selected player and whether selection is automatic or
manual. Selecting a player turns off automatic switching so another playing
application cannot take over. It does not start or pause playback.

Press `a` to turn automatic switching back on. Automatic selection keeps the
current player while it reports playing, then looks for another playing player
when it pauses or closes. You can also select a player at startup:

```sh
python -m lyrics.lyrics_in_terminal vlc
```

Native MPD is included when `python-mpd2` is installed and the configured MPD
server is reachable. If no players are available, `Tab` leaves the selection
unchanged. You can still switch players when the current player has closed.

To use a different cycling key, set `cycle-player` in the `[BINDINGS]` section of
`~/.config/lyrics-in-terminal/lyrics.cfg`:

```ini
[BINDINGS]
cycle-player=tab
```

Existing configurations get the default Tab binding without being rewritten.

## Auto-scroll

Timestamped LRCLIB lyrics follow the player's playback position, with the current
line highlighted. Pausing freezes the position and seeking moves to the new
line. This works with MPRIS players that expose Position and with MPD's elapsed
time. Lyrics without timestamps and players without position information remain
manually scrollable.

Auto-scroll is enabled by default. Press `s` to turn it off or on. Scrolling or
searching manually pauses following; press `s` to resume, or change tracks.
The status bar shows whether following is on, off, manual, or unavailable.
Wrapping and terminal resizing preserve the timing-to-line mapping.

To change the defaults in `~/.config/lyrics-in-terminal/lyrics.cfg`:

```ini
[OPTIONS]
autoscroll=on

[BINDINGS]
autoscrolltoggle=s
```

Existing configurations work without adding these entries. Timing metadata is
cached beside the plain text in a `.json` sidecar. Old matching text caches can
gain timing with one lookup; cached text is never replaced during this upgrade.
Manually edited or unmatched text stays manual. Delete a track's cache with `d`
and restart the program to request fresh text and timing. While following,
updates use the smaller of 250 ms and the configured `interval`; otherwise the
configured interval is used. No approximate scrolling is applied to untimed lyrics.

![lyrics](https://raw.githubusercontent.com/Jugran/lyrics-in-terminal/master/images/001.png)
![lyrics](https://raw.githubusercontent.com/Jugran/lyrics-in-terminal/master/images/003.png)

## Supported Players
Almost all of the mpris specification compliant media players are supported, including -
* Spotify
* VLC Media player
* Rhythmbox
* Audacious
* Music Player Daemon (MPD)

> With version 1.4.1 and above, browser media detection is also possible.

> For MPD player support install `python-mpd2` package as well.

## Wiki

#### [Installation](https://github.com/Jugran/lyrics-in-terminal/wiki/Installation)
#### [Usage](https://github.com/Jugran/lyrics-in-terminal/wiki/Usage)
#### [Keybindings](https://github.com/Jugran/lyrics-in-terminal/wiki/Keybindings)
#### [Configuration File](https://github.com/Jugran/lyrics-in-terminal/wiki/Configuration-File)

License
----
MIT
- - - -
