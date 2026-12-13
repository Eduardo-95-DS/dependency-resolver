"""Hand-made repositories with answers worked out by hand, plus random ones
against brute force."""

import json

from depsolve.check import run
from depsolve.reference import check_plan
from depsolve.repo import Repository
from depsolve.resolve import core_is_unsatisfiable, resolve


def repo(packages):
    """packages: {name: {version: (depends, conflicts)}}"""
    return Repository({"packages": {
        n: [{"version": v, "depends": d, "conflicts": c} for v, (d, c) in vs.items()]
        for n, vs in packages.items()}})


def answer(r, *req):
    res = resolve(r, list(req))
    assert res.ok, res.explanation
    return res.as_dict()


def test_newest_versions():
    r = repo({"app": {"1.0": ([], []), "2.0": (["lib ^1"], [])},
              "lib": {"1.0.0": ([], []), "1.4.0": ([], []), "2.0.0": ([], [])}})
    assert answer(r, "app") == {"app": "2.0", "lib": "1.4.0"}


def test_dependencies_only_when_needed():
    r = repo({"app": {"1.0": ([], [])}, "lib": {"1.0": ([], [])}})
    assert answer(r, "app") == {"app": "1.0"}


def test_backtracks_to_an_older_version():
    # app 2.0 needs lib >=2, but tool needs lib <2; so app falls back to 1.0.
    r = repo({"app": {"1.0": (["lib >=1"], []), "2.0": (["lib >=2"], [])},
              "tool": {"1.0": (["lib <2"], [])},
              "lib": {"1.0": ([], []), "2.0": ([], [])}})
    assert answer(r, "app", "tool") == {"app": "1.0", "tool": "1.0", "lib": "1.0"}


def test_diamond_picks_a_shared_version():
    r = repo({"top": {"1.0": (["left", "right"], [])},
              "left": {"1.0": (["base >=1.2"], [])},
              "right": {"1.0": (["base <1.5"], [])},
              "base": {"1.0": ([], []), "1.2": ([], []), "1.4": ([], []), "1.6": ([], [])}})
    assert answer(r, "top")["base"] == "1.4"


def test_conflict_forces_older_version():
    r = repo({"app": {"1.0": ([], []), "2.0": ([], ["db <3"])},
              "db": {"2.0": ([], []), "3.0": ([], [])}})
    assert answer(r, "app", "db ==2.0") == {"app": "1.0", "db": "2.0"}


def test_cycle():
    r = repo({"a": {"1.0": (["b"], [])}, "b": {"1.0": (["a"], [])}})
    assert answer(r, "a") == {"a": "1.0", "b": "1.0"}


def test_impossible_request_is_explained():
    r = repo({"app": {"1.0": (["lib >=2"], [])}, "lib": {"1.0": ([], [])}})
    res = resolve(r, ["app"])
    assert not res.ok
    assert set(res.packages) == {"app", "lib"}
    assert "app 1.0 depends on lib >=2." in res.explanation
    assert core_is_unsatisfiable(res)


def test_missing_packages():
    r = repo({"app": {"1.0": (["ghost ^1"], []), "0.9": ([], [])}})
    assert answer(r, "app") == {"app": "0.9"}
    res = resolve(r, ["app ==1.0"])
    assert not res.ok and "app 1.0 depends on ghost ^1, which doesn't exist." in res.explanation
    res = resolve(r, ["nothere"])
    assert not res.ok and res.explanation == ["You asked for nothere *, but there is no package nothere."]


def test_checker_rejects_bad_answers():
    r = repo({"app": {"1.0": (["lib ^1"], [])}, "lib": {"1.0": ([], []), "2.0": ([], [])}, "x": {"1.0": ([], [])}})
    idx = r.raw
    assert check_plan(idx, ["app"], {"app": "1.0", "lib": "1.0"}) == []
    assert check_plan(idx, ["app"], {"app": "1.0", "lib": "2.0"})  # dependency not met
    assert check_plan(idx, ["app"], {"app": "1.0", "lib": "1.0", "x": "1.0"})  # x not needed
    assert check_plan(idx, ["app"], {"app": "3.0", "lib": "1.0"})  # no such version


def test_random_repositories_match_brute_force():
    c = run(1500, seed=7, show=0)
    assert c["mismatch"] == c["checker"] == c["bad_core"] == c["unnamed"] == 0
    assert c["solvable"] > 400 and c["impossible"] > 400


def test_cli(tmp_path, capsys):
    from depsolve.cli import main
    r = repo({"app": {"1.0": (["lib ^1"], [])}, "lib": {"1.0": ([], []), "1.3": ([], [])}})
    p = tmp_path / "index.json"
    p.write_text(json.dumps(r.raw))
    assert main(["resolve", str(p), "app", "--check"]) == 0
    out = capsys.readouterr().out
    assert "lib 1.3" in out and "Checker: answer is valid" in out
