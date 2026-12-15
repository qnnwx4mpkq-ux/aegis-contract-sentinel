"""Tests for the SARIF reporter."""

import json

from aegis.models import Change, DiffReport, SEVERITY_ERROR, SEVERITY_INFO
from aegis.reporter import render_sarif


def test_render_sarif_is_valid_structure():
    report = DiffReport()
    report.add(Change("TYPE_CHANGED", SEVERITY_ERROR, "/a::GET", "Type changed integer -> string"))
    report.add(Change("TYPE_WIDENED", SEVERITY_INFO, "/b::GET", "Type widened"))

    data = json.loads(render_sarif(report))

    assert data["version"] == "2.1.0"
    assert data["runs"][0]["tool"]["driver"]["name"] == "Aegis"
    results = data["runs"][0]["results"]
    assert len(results) == 2
    assert results[0]["ruleId"] == "TYPE_CHANGED"
    assert results[0]["level"] == "error"
    assert results[1]["level"] == "note"


def test_render_sarif_rules_are_deduplicated():
    report = DiffReport()
    report.add(Change("PATH_REMOVED", SEVERITY_ERROR, "/a", "removed"))
    report.add(Change("PATH_REMOVED", SEVERITY_ERROR, "/b", "removed"))

    data = json.loads(render_sarif(report))

    rules = data["runs"][0]["tool"]["driver"]["rules"]
    assert len(rules) == 1
    assert len(data["runs"][0]["results"]) == 2
