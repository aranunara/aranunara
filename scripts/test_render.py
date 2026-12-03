import re

from render import languages, nice_max, smooth_path, streaks, weekly


def test_streaks():
    assert streaks([]) == (0, 0)
    assert streaks([1, 1, 0, 1, 1, 1]) == (3, 3)
    assert streaks([1, 1, 1, 0, 2, 0]) == (1, 3)  # today=0 keeps yesterday's streak
    assert streaks([1, 0, 0]) == (0, 1)


def test_languages_excludes_markup_and_sums_to_one():
    repo = lambda *ls: {"languages": {"edges": [{"size": s, "node": {"name": n}} for n, s in ls]}}
    user = {"repositories": {"nodes": [repo(("Go", 60), ("HTML", 999)), repo(("Go", 20), ("TypeScript", 20))]}}
    got = languages(user)
    assert [n for n, _ in got] == ["Go", "TypeScript"]
    assert abs(sum(p for _, p in got) - 1) < 1e-9


def test_weekly_ignores_future_days():
    day = lambda d, c: {"date": d, "contributionCount": c}
    cal = {"weeks": [{"contributionDays": [day("2026-11-29", 2), day("2026-11-30", 3)]},
                     {"contributionDays": [day("2026-12-06", 9)]}]}
    assert weekly(cal, "2026-11-30") == [("2026-11-29", 5)]


def test_nice_max():
    assert [nice_max(v) for v in (0, 7, 13, 120, 201, 410)] == [1, 7, 15, 150, 250, 450]


def test_smooth_path_never_overshoots():
    pts = [(i * 10.0, y) for i, y in enumerate([100, 100, 0, 100, 40, 40, 100])]
    nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", smooth_path(pts))]
    ys = nums[1::2]
    assert min(ys) >= 0 and max(ys) <= 100


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
