"""Breakage detection engine.

Compares two OpenAPI 3.x documents (already parsed into dicts) and reports
changes that can break existing clients.

Design goals:
  * Conservative: only flag a change as breaking when it genuinely removes or
    tightens something a client may rely on. Additive changes are non-breaking.
  * Schema-aware: resolves ``$ref`` pointers against the document so that
    component schemas are compared by their real structure.
  * Dependency-free: uses only the Python standard library.
"""

from __future__ import annotations

from typing import Any

from .models import (
    SEVERITY_ERROR,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    Change,
    DiffReport,
)

HTTP_METHODS = {
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "head",
    "options",
    "trace",
}

# Type widenings that are safe; anything else that changes a type is breaking.
_SAFE_TYPE_WIDENINGS = {("integer", "number")}

# A permissive type accepts every value the strict type accepts.
_TYPE_ACCEPTS = {
    "number": {"number", "integer"},
    "integer": {"integer"},
    "string": {"string"},
    "boolean": {"boolean"},
    "array": {"array"},
    "object": {"object"},
    "null": {"null"},
}


def resolve_ref(doc: dict[str, Any], node: Any, _seen: set[str] | None = None) -> Any:
    """Resolve local ``$ref`` pointers (e.g. ``#/components/schemas/Foo``)."""
    if not isinstance(node, dict) or "$ref" not in node:
        return node
    ref = node["$ref"]
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return node  # external refs are out of scope for the minimal engine
    _seen = _seen or set()
    if ref in _seen:
        return {}  # break cycles conservatively
    _seen = _seen | {ref}

    target: Any = doc
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(target, dict) or part not in target:
            return {}
        target = target[part]
    return resolve_ref(doc, target, _seen)


def _schema_of_parameter(doc: dict[str, Any], param: dict[str, Any]) -> dict[str, Any]:
    schema = resolve_ref(doc, param.get("schema", {}))
    return schema if isinstance(schema, dict) else {}


def _param_key(param: dict[str, Any]) -> tuple[str, str]:
    """Parameters are uniquely identified by (name, location)."""
    return (str(param.get("name", "")), str(param.get("in", "")))


def _iter_parameters(doc: dict[str, Any], operation: dict[str, Any]) -> list[dict[str, Any]]:
    """Return path-level + operation-level parameters, operation overrides win."""
    params: dict[tuple[str, str], dict[str, Any]] = {}
    for p in operation.get("parameters", []) or []:
        p = resolve_ref(doc, p)
        if isinstance(p, dict):
            params[_param_key(p)] = p
    return list(params.values())


def compare(baseline: dict[str, Any], candidate: dict[str, Any]) -> DiffReport:
    """Compare two OpenAPI documents and return a :class:`DiffReport`.

    ``baseline`` is the published/old contract; ``candidate`` is the proposed
    new one. Only removals and tightenings are reported as breaking.
    """
    report = DiffReport()

    base_paths = baseline.get("paths", {}) or {}
    cand_paths = candidate.get("paths", {}) or {}
    if not isinstance(base_paths, dict):
        base_paths = {}
    if not isinstance(cand_paths, dict):
        cand_paths = {}

    for path in sorted(set(base_paths) - set(cand_paths)):
        report.add(
            Change(
                code="PATH_REMOVED",
                severity=SEVERITY_ERROR,
                location=f"paths{path}",
                message=f"Path '{path}' was removed",
                detail="Existing clients calling this path will receive 404.",
            )
        )

    for path in sorted(set(base_paths) & set(cand_paths)):
        base_item = base_paths[path]
        cand_item = cand_paths[path]
        if not isinstance(base_item, dict) or not isinstance(cand_item, dict):
            continue

        base_ops = {k.lower(): v for k, v in base_item.items() if k.lower() in HTTP_METHODS}
        cand_ops = {k.lower(): v for k, v in cand_item.items() if k.lower() in HTTP_METHODS}

        for method in sorted(set(base_ops) - set(cand_ops)):
            report.add(
                Change(
                    code="METHOD_REMOVED",
                    severity=SEVERITY_ERROR,
                    location=f"{path}::{method.upper()}",
                    message=f"Operation {method.upper()} {path} was removed",
                    detail=" Clients using this operation will break.",
                )
            )

        for method in sorted(set(base_ops) & set(cand_ops)):
            base_op = base_ops[method]
            cand_op = cand_ops[method]
            if not isinstance(base_op, dict) or not isinstance(cand_op, dict):
                continue
            loc = f"{path}::{method.upper()}"
            _compare_parameters(baseline, candidate, base_op, cand_op, loc, report)
            _compare_request_body(baseline, candidate, base_op, cand_op, loc, report)
            _compare_responses(baseline, candidate, base_op, cand_op, loc, report)

    return report


def _compare_parameters(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    base_op: dict[str, Any],
    cand_op: dict[str, Any],
    loc: str,
    report: DiffReport,
) -> None:
    base_params = {_param_key(p): p for p in _iter_parameters(baseline, base_op)}
    cand_params = {_param_key(p): p for p in _iter_parameters(candidate, cand_op)}

    for key in sorted(set(base_params) - set(cand_params)):
        report.add(
            Change(
                code="PARAMETER_REMOVED",
                severity=SEVERITY_ERROR,
                location=f"{loc}::param:{key[0]}@{key[1]}",
                message=f"Parameter '{key[0]}' (in {key[1]}) was removed",
            )
        )

    for key in sorted(set(base_params) & set(cand_params)):
        bp, cp = base_params[key], cand_params[key]
        where = f"{loc}::param:{key[0]}@{key[1]}"
        if not cp.get("required", False) and bp.get("required", False):
            report.add(
                Change(
                    code="PARAMETER_RELAXED",
                    severity=SEVERITY_INFO,
                    location=where,
                    message=f"Parameter '{key[0]}' is no longer required (additive)",
                )
            )
        elif cp.get("required", False) and not bp.get("required", False):
            report.add(
                Change(
                    code="PARAMETER_BECAME_REQUIRED",
                    severity=SEVERITY_ERROR,
                    location=where,
                    message=f"Parameter '{key[0]}' became required",
                    detail="Existing clients that omit it will now fail validation.",
                )
            )
        _compare_schemas(
            baseline,
            candidate,
            _schema_of_parameter(baseline, bp),
            _schema_of_parameter(candidate, cp),
            where,
            report,
        )


def _compare_request_body(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    base_op: dict[str, Any],
    cand_op: dict[str, Any],
    loc: str,
    report: DiffReport,
) -> None:
    base_body = base_op.get("requestBody")
    cand_body = cand_op.get("requestBody")
    if base_body and not cand_body:
        report.add(
            Change(
                code="REQUEST_BODY_REMOVED",
                severity=SEVERITY_ERROR,
                location=f"{loc}::requestBody",
                message="Request body was removed",
            )
        )
    elif base_body and cand_body:
        base_req = bool(resolve_ref(baseline, base_body).get("required", False))
        cand_req = bool(resolve_ref(candidate, cand_body).get("required", False))
        if cand_req and not base_req:
            report.add(
                Change(
                    code="REQUEST_BODY_BECAME_REQUIRED",
                    severity=SEVERITY_ERROR,
                    location=f"{loc}::requestBody",
                    message="Request body became required",
                )
            )


def _compare_responses(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    base_op: dict[str, Any],
    cand_op: dict[str, Any],
    loc: str,
    report: DiffReport,
) -> None:
    base_resp = base_op.get("responses", {}) or {}
    cand_resp = cand_op.get("responses", {}) or {}
    for status in sorted(set(base_resp) - set(cand_resp)):
        report.add(
            Change(
                code="RESPONSE_REMOVED",
                severity=SEVERITY_ERROR,
                location=f"{loc}::response:{status}",
                message=f"Response status '{status}' was removed",
                detail="Clients relying on this status will get an undocumented one.",
            )
        )
    for status in sorted(set(base_resp) & set(cand_resp)):
        _compare_schemas(
            baseline,
            candidate,
            _content_schema(baseline, base_resp[status]),
            _content_schema(candidate, cand_resp[status]),
            f"{loc}::response:{status}",
            report,
        )


def _content_schema(doc: dict[str, Any], response: Any) -> dict[str, Any]:
    response = resolve_ref(doc, response)
    if not isinstance(response, dict):
        return {}
    content = response.get("content", {}) or {}
    for media in ("application/json", "application/*+json", "*/*"):
        if media in content:
            return resolve_ref(doc, content[media].get("schema", {}))
    if content:
        first = next(iter(content.values()))
        return resolve_ref(doc, first.get("schema", {}))
    return {}


def _compare_schemas(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    base_schema: dict[str, Any],
    cand_schema: dict[str, Any],
    loc: str,
    report: DiffReport,
) -> None:
    if not isinstance(base_schema, dict) or not isinstance(cand_schema, dict):
        return
    base_schema = resolve_ref(baseline, base_schema)
    cand_schema = resolve_ref(candidate, cand_schema)
    if not isinstance(base_schema, dict) or not isinstance(cand_schema, dict):
        return

    base_props = base_schema.get("properties", {}) or {}
    cand_props = cand_schema.get("properties", {}) or {}
    if not isinstance(base_props, dict):
        base_props = {}
    if not isinstance(cand_props, dict):
        cand_props = {}

    for prop in sorted(set(base_props) - set(cand_props)):
        report.add(
            Change(
                code="SCHEMA_PROPERTY_REMOVED",
                severity=SEVERITY_ERROR,
                location=f"{loc}::field:{prop}",
                message=f"Field '{prop}' was removed from schema",
            )
        )

    base_required = set(base_schema.get("required", []) or [])
    cand_required = set(cand_schema.get("required", []) or [])
    for prop in sorted(cand_required - base_required):
        existed = prop in base_props
        report.add(
            Change(
                code="FIELD_BECAME_REQUIRED",
                severity=SEVERITY_ERROR,
                location=f"{loc}::field:{prop}",
                message=(
                    f"Field '{prop}' became required" if existed
                    else f"New required field '{prop}' introduced"
                ),
                detail="Responses/clients omitting this field now fail validation.",
            )
        )

    for prop in sorted(set(base_props) & set(cand_props)):
        _compare_field(baseline, candidate, base_props[prop], cand_props[prop], f"{loc}::field:{prop}", report)

    base_enum = base_schema.get("enum")
    cand_enum = cand_schema.get("enum")
    if isinstance(base_enum, list) and isinstance(cand_enum, list):
        for value in sorted(set(base_enum) - set(cand_enum), key=str):
            report.add(
                Change(
                    code="ENUM_VALUE_REMOVED",
                    severity=SEVERITY_ERROR,
                    location=loc,
                    message=f"Enum value {value!r} was removed",
                )
            )


def _compare_field(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    base: Any,
    cand: Any,
    loc: str,
    report: DiffReport,
) -> None:
    base = resolve_ref(baseline, base)
    cand = resolve_ref(candidate, cand)
    if not isinstance(base, dict) or not isinstance(cand, dict):
        return

    base_type = base.get("type")
    cand_type = cand.get("type")
    if base_type and cand_type and base_type != cand_type:
        if (base_type, cand_type) in _SAFE_TYPE_WIDENINGS:
            report.add(
                Change(
                    code="TYPE_WIDENED",
                    severity=SEVERITY_INFO,
                    location=loc,
                    message=f"Type widened {base_type} -> {cand_type} (additive)",
                )
            )
        elif cand_type not in _TYPE_ACCEPTS.get(base_type, set()):
            report.add(
                Change(
                    code="TYPE_CHANGED",
                    severity=SEVERITY_ERROR,
                    location=loc,
                    message=f"Type changed {base_type} -> {cand_type}",
                    detail="Values valid under the old contract may be invalid now.",
                )
            )

    _compare_schemas(baseline, candidate, base, cand, loc, report)
