import sys
from itertools import pairwise
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import recorder


def test_meter_is_dark_in_silence_and_full_when_loud():
    assert recorder.meter(0.0) == 0
    assert recorder.meter(0.004) >= 1  # the quietest speech still shows
    assert recorder.meter(0.03) < recorder.meter(0.12)
    assert recorder.meter(1.0) == recorder.SEGMENTS


def test_level_bars_are_dots_in_silence_and_grow_into_lines_with_sound():
    assert recorder.bar_level(0.0) == 0  # a dead microphone: a still row of dots
    assert recorder.bar_level(0.004) >= 1  # room noise on a live microphone already moves them
    assert recorder.bar_level(0.004) < recorder.bar_level(0.02) < recorder.bar_level(0.12)
    assert recorder.bar_level(1.0) == recorder.BAR_STEPS
    for shape in recorder.BAR_SHAPES:
        assert recorder.bar_heights(0, shape) == [recorder.BAR_W] * recorder.BARS  # as tall as wide: circles
        quiet, loud = recorder.bar_heights(2, shape), recorder.bar_heights(recorder.BAR_STEPS, shape)
        assert all(recorder.BAR_W < q < l <= recorder.BAR_MAX for q, l in zip(quiet, loud, strict=True))
        assert max(loud) == recorder.BAR_MAX  # the tallest bar uses the whole height


def test_me_climbs_the_left_side_and_them_the_right():
    me = [recorder.segment_angles("me", index) for index in range(recorder.SEGMENTS)]
    them = [recorder.segment_angles("them", index) for index in range(recorder.SEGMENTS)]
    assert all(90 < start and end < 270 for start, end in me)  # left half of the ring
    assert all(-90 < start and end < 90 for start, end in them)  # right half
    assert me[0][0] < me[-1][0] and them[0][0] > them[-1][0]  # both start at the bottom and go up
    assert all(abs(a[1] - b[0]) < 1e-9 for a, b in pairwise(me))  # no gaps or overlaps
