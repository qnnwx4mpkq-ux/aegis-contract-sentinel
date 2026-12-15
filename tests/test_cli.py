"""Integration tests for the CLI, including CI exit-code behaviour."""

import json

from aegis.cli import main

_OK = {"get": {"responses": {"200": {"description": "ok"}}}}


def _write(path, doc):
    path.write_text(json.dumps({"openapi": "3.0.3", "paths": doc}), encoding="utf-8")


def test_diff_text_and_exit_zero(tmp_path, capsys):
    base = tmp_path / "base.json"
    cand = tmp_path / "cand.json"
    _write(base, {"/a": _OK})
    _write(cand, {"/a": _OK})

    code = main(["diff", str(base), str(cand), "--format", "text"])
    assert code == 0
    out = capsys.readouterr().out
    assert "No contract differences" in out


def test_fail_on_breaking_returns_one(tmp_path, capsys):
    base = tmp_path / "base.json"
    cand = tmp_path / "cand.json"
    _write(base, {"/a": _OK, "/gone": _OK})
    _write(cand, {"/a": _OK})

    code = main(["diff", str(base), str(cand), "--fail-on-breaking"])
    assert code == 1


def test_json_format_and_output_file(tmp_path):
    base = tmp_path / "base.json"
    cand = tmp_path / "cand.json"
    out = tmp_path / "report.json"
    _write(base, {"/a": _OK})
    _write(cand, {"/a": _OK})

    code = main(["diff", str(base), str(cand), "-f", "json", "-o", str(out)])
    assert code == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["summary"]["total"] == 0
    assert data["summary"]["has_breaking_changes"] is False


def test_missing_file_returns_error_code(tmp_path):
    code = main(["diff", str(tmp_path / "nope.json"), str(tmp_path / "x.json")])
    assert code == 2
