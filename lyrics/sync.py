"""Line timing and layout data for synchronized lyrics."""

from dataclasses import dataclass, field
import math
import re
from typing import List, Optional


@dataclass
class LyricsData:
    lines: List[str]
    timestamps: List[Optional[float]] = field(default_factory=list)


TIME_TAG = re.compile(r'\[(\d+):([0-5]\d(?:\.\d+)?)\]')
WORD_TAG = re.compile(r'<\d+:[0-5]\d(?:\.\d+)?>')


def parse_lrc(text):
    """Expand repeated timestamps and sort cues into playback order."""
    if not isinstance(text, str):
        return LyricsData([])

    offsets = re.findall(r'^\s*\[offset:([+-]?\d+)\]\s*$', text, re.M | re.I)
    offset = int(offsets[-1]) / 1000 if offsets else 0
    cues = []
    for line in text.lstrip('\ufeff').splitlines():
        line = line.lstrip()
        stamps = []
        match = TIME_TAG.match(line)
        while match:
            stamp = int(match[1]) * 60 + float(match[2]) - offset
            if math.isfinite(stamp):
                stamps.append(max(0, stamp))
            line = line[match.end():].lstrip()
            match = TIME_TAG.match(line)
        if stamps:
            lyric = WORD_TAG.sub('', line).strip()
            cues.extend((stamp, lyric) for stamp in stamps)

    cues.sort(key=lambda cue: cue[0])
    if not any(line for _, line in cues):
        return LyricsData([])
    return LyricsData([line for _, line in cues], [stamp for stamp, _ in cues])


def align_timing(lines, timed):
    """Attach timing to matching cached text without changing user edits."""
    cached = [(index, ' '.join(line.split()).casefold())
              for index, line in enumerate(lines) if line.strip()]
    fetched = [(index, ' '.join(line.split()).casefold())
               for index, line in enumerate(timed.lines) if line.strip()]
    if not timed.timestamps or [text for _, text in cached] != [text for _, text in fetched]:
        return LyricsData(lines)
    timestamps = [None] * len(lines)
    for (cached_index, _), (timed_index, _) in zip(cached, fetched):
        timestamps[cached_index] = timed.timestamps[timed_index]
    return LyricsData(lines, timestamps)


def valid_timestamps(timestamps, lines):
    """Validate timing sidecars before using them to index displayed lyrics."""
    if not isinstance(timestamps, list):
        return False
    if not timestamps:
        return True
    if len(timestamps) != len(lines):
        return False
    previous = -1
    for stamp in timestamps:
        if stamp is None:
            continue
        if (isinstance(stamp, bool) or not isinstance(stamp, (int, float)) or
                not math.isfinite(stamp) or stamp < previous or stamp < 0):
            return False
        previous = stamp
    return True
