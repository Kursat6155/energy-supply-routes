import math
import re

from supplyroutes.seagraph import dijkstra, path_nodes


def test_docs_exist_and_have_exercises():
    for name in ("docs/data.md", "docs/00_basics.md", "docs/01_sea_routes.md"):
        with open(name, encoding="utf-8") as handle:
            text = handle.read()
        assert "## Exercises" in text, name
        assert "<summary>Short answers</summary>" in text, name
        exercise_section = text.split("## Exercises", 1)[1]
        numberals_in_answers = re.findall(r"^\d\. ", exercise_section, flags=re.MULTILINE)
        assert len(numberals_in_answers) >= 6, name  # questions plus answers


def test_doc00_answers():
    # 100 Mt crude in 2024 -> 100*7.33/366 mb/d.
    assert math.isclose(100.0 * 7.33 / 366.0, 2.0027322404371584)
    # 50 Mt LNG in 2024 -> 50*48/366 Bcf/d.
    assert math.isclose(50.0 * 48.0 / 366.0, 6.557377049180328)
    # 100 Mt LNG in 2024 -> 100*48/366.
    assert math.isclose(100.0 * 48.0 / 366.0, 13.114754098360656)


def test_doc01_shortest_path_and_avoidance_answers():
    adj = [
        [(1, 4), (2, 2), (4, 12)],
        [(0, 4), (2, 1), (3, 5)],
        [(0, 2), (1, 1), (3, 8), (4, 10)],
        [(1, 5), (2, 8), (4, 2)],
        [(0, 12), (2, 10), (3, 2)],
    ]
    dist, prev = dijkstra(adj, 0, 4)
    assert math.isclose(dist[4], 10.0)
    assert path_nodes(prev, 4) == [0, 2, 1, 3, 4]
    dist_a, prev_a = dijkstra(adj, 0, 3)
    assert math.isclose(dist_a[3], 8.0)
    assert path_nodes(prev_a, 3) == [0, 2, 1, 3]
    dist_c, prev_c = dijkstra(adj, 2, 4)
    assert math.isclose(dist_c[4], 8.0)
    assert path_nodes(prev_c, 4) == [2, 1, 3, 4]
    p = (260.2 - 134.8) / 138.9
    assert math.isclose(p, 0.902807774, abs_tol=1e-6)


def test_doc_data_answers():
    assert 1000.0 * 10000.0 / 20000.0 == 500.0
