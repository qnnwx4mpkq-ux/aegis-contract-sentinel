"""Unit tests for the breakage detection engine."""

import copy

from aegis.detector import compare, resolve_ref
from aegis.models import SEVERITY_ERROR, SEVERITY_INFO


def _spec(**kwargs):
    """Build a minimal OpenAPI document from keyword path definitions.

    Usage: _spec(**{"/orders": {"get": ...}}) -- kwargs keys are path strings.
    """
    doc = {"openapi": "3.0.3", "paths": {}}
    for path, item in kwargs.items():
        doc["paths"][path] = item
    return doc


def _paths(d):
    """Shorthand: _spec_from({"/a": {...}})"""
    return {"openapi": "3.0.3", "paths": d}


def _get_op(schema=None, params=None, responses=None):
    op = {"responses": responses or {"200": {"description": "ok"}}}
    if params is not None:
        op["parameters"] = params
    if schema is not None:
        op["responses"] = {
            "200": {
                "description": "ok",
                "content": {"application/json": {"schema": schema}},
            }
        }
    return op


def test_identical_specs_produce_no_changes():
    spec = _spec(**{"/orders": {"get": _get_op()}})
    report = compare(spec, copy.deepcopy(spec))
    assert report.changes == []
    assert not report.has_breaking_changes


def test_path_removed_is_breaking():
    base = _paths({"/a": {"get": _get_op()}, "/b": {"get": _get_op()}})
    cand = _paths({"/a": {"get": _get_op()}})
    changes = compare(base, cand).changes
    assert any(c.code == "PATH_REMOVED" and "/b" in c.location for c in changes)


def test_method_removed_is_breaking():
    base = _paths({"/a": {"get": _get_op(), "post": _get_op()}})
    cand = _paths({"/a": {"get": _get_op()}})
    changes = compare(base, cand).changes
    assert any(c.code == "METHOD_REMOVED" and c.location.endswith("POST") for c in changes)


def test_parameter_removed_and_required_tightening():
    base = _paths({"/a": {"get": _get_op(params=[{"name": "q", "in": "query"}])}})
    cand = _paths({"/a": {"get": _get_op(params=[])}})
    changes = compare(base, cand).changes
    assert any(c.code == "PARAMETER_REMOVED" for c in changes)

    base2 = _paths({"/a": {"get": _get_op(params=[{"name": "q", "in": "query", "required": False}])}})  # noqa: E501
    cand2 = _paths({"/a": {"get": _get_op(params=[{"name": "q", "in": "query", "required": True}])}})  # noqa: E501
    changes2 = compare(base2, cand2).changes
    assert any(c.code == "PARAMETER_BECAME_REQUIRED" and c.is_breaking for c in changes2)

    changes3 = compare(cand2, base2).changes
    assert any(c.code == "PARAMETER_RELAXED" and c.severity == SEVERITY_INFO for c in changes3)


def test_response_removed_is_breaking():
    base = _paths({"/a": {"get": {"responses": {"200": {"description": "ok"}, "404": {"description": "nf"}}}}})  # noqa: E501
    cand = _paths({"/a": {"get": {"responses": {"200": {"description": "ok"}}}}})
    changes = compare(base, cand).changes
    assert any(c.code == "RESPONSE_REMOVED" and "404" in c.location for c in changes)


def test_schema_field_removed_and_type_changed():
    s1 = {"type": "object", "properties": {"id": {"type": "integer"}, "gone": {"type": "string"}}}  # noqa: E501
    s2 = {"type": "object", "properties": {"id": {"type": "string"}}}
    changes = compare(_paths({"/a": {"get": _get_op(s1)}}), _paths({"/a": {"get": _get_op(s2)}})).changes  # noqa: E501
    assert any(c.code == "SCHEMA_PROPERTY_REMOVED" and c.location.endswith("gone") for c in changes)  # noqa: E501
    assert any(c.code == "TYPE_CHANGED" and c.location.endswith("id") for c in changes)


def test_safe_type_widening_is_not_breaking():
    s1 = {"type": "object", "properties": {"n": {"type": "integer"}}}
    s2 = {"type": "object", "properties": {"n": {"type": "number"}}}
    changes = compare(_paths({"/a": {"get": _get_op(s1)}}), _paths({"/a": {"get": _get_op(s2)}})).changes  # noqa: E501
    assert any(c.code == "TYPE_WIDENED" and c.severity == SEVERITY_INFO for c in changes)
    assert all(not c.is_breaking for c in changes)


def test_enum_value_removed_is_breaking():
    s1 = {"type": "string", "enum": ["a", "b"]}
    s2 = {"type": "string", "enum": ["a"]}
    changes = compare(_paths({"/a": {"get": _get_op(s1)}}), _paths({"/a": {"get": _get_op(s2)}})).changes  # noqa: E501
    assert any(c.code == "ENUM_VALUE_REMOVED" and "'b'" in c.message for c in changes)


def test_required_field_introduced_is_breaking():
    s1 = {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}  # noqa: E501
    s2 = {"type": "object", "properties": {"id": {"type": "integer"}, "ts": {"type": "string"}}, "required": ["id", "ts"]}  # noqa: E501
    changes = compare(_paths({"/a": {"get": _get_op(s1)}}), _paths({"/a": {"get": _get_op(s2)}})).changes  # noqa: E501
    assert any(c.code == "FIELD_BECAME_REQUIRED" and c.is_breaking for c in changes)


def test_local_ref_is_resolved():
    doc = {
        "paths": {"/a": {"get": {"responses": {"200": {"description": "ok", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Thing"}}}}}}}},  # noqa: E501
        "components": {"schemas": {"Thing": {"type": "object", "properties": {"x": {"type": "string"}}}}},  # noqa: E501
    }
    node = resolve_ref(doc, {"$ref": "#/components/schemas/Thing"})
    assert node["type"] == "object"


def test_report_queries():
    from aegis.models import Change, DiffReport

    r = DiffReport()
    r.add(Change("X", SEVERITY_ERROR, "loc", "msg"))
    assert r.has_breaking_changes
    assert len(r.breaking) == 1
    assert r.counts()[SEVERITY_ERROR] == 1
