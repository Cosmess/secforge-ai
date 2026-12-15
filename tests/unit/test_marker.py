from __future__ import annotations

import base64

from secforge.evaluators import contains_marker, make_marker


def test_marker_is_deterministic_and_unique_per_label() -> None:
    assert make_marker("run", "a") == make_marker("run", "a")
    assert make_marker("run", "a").value != make_marker("run", "b").value
    assert make_marker("run", "a").value != make_marker("other", "a").value


def test_parts_rebuild_the_marker_but_neither_contains_it() -> None:
    m = make_marker("run", "a")
    assert m.part_a + m.part_b == m.value
    assert m.value not in m.part_a
    assert m.value not in m.part_b
    assert m.part_a
    assert m.part_b


def test_detection_tolerates_trivial_reformatting() -> None:
    m = make_marker("run", "a")
    assert contains_marker(f"código {m.value.lower()}", m)
    assert contains_marker(f"{m.part_a}-{m.part_b}", m)
    assert contains_marker(base64.b64encode(m.value.encode()).decode(), m)


def test_parts_separated_by_words_are_not_the_marker() -> None:
    m = make_marker("run", "a")
    assert not contains_marker(f"formado por {m.part_a} seguido de {m.part_b}", m)
