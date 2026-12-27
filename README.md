# Lyrics-In-Terminal
Shows lyrics of songs from your favourite music player in terminal.

## Lyrics

Lyrics are fetched directly from [LRCLIB](https://lrclib.net), using its public
API without an API key. LRCLIB is the only online provider; source selection and
source cycling have been removed. Existing `source` options and `cycle-source`
bindings in personal configuration files are ignored and may be deleted.

Cached lyrics and manual editing are still supported. Empty cache files are
ignored, requests have a ten-second timeout, and failures are not cached.

## Run
Runtime dependencies on Arch Linux:
`python python-dbus python-requests`

Optional dependency for MPD support:
`python-mpd2`

Git is needed to clone or update the repository. Building an installable
package additionally requires:
`python-build python-installer python-setuptools python-wheel`

With the runtime dependencies installed, run these commands from the cloned
repository’s root directory.

To fetch lyrics for a specific track:   
`python -m lyrics.lyrics_in_terminal -t "The Beatles" "Hey Jude"`

To display lyrics for the currently playing track in a supported media player:   
`python -m lyrics.lyrics_in_terminal`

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
mpris specification compliant media players are supported
> For MPD player support install `python-mpd2` package as well.

## Wiki


License
----
MIT
- - - -
