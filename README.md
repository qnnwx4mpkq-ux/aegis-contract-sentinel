# Aegis

> **API Contract Drift Sentinel** — catch breaking changes in your OpenAPI contract *before* they ship.

Aegis compares two versions of an OpenAPI 3.x specification and tells you exactly
what an existing client would break on. It is a single, dependency-free CLI that
slots straight into CI: run it on every PR that touches an API spec, and fail the
build when a backwards-incompatible change sneaks in.

## The problem it solves

You publish `/orders`. A teammate ships v2 and, without meaning to:

- deletes the `POST /orders` operation,
- changes `id` from `integer` to `string`,
- removes `"closed"` from the `status` enum,
- makes a new response field required,
- adds a mandatory `tenant` header.

Every one of these silently breaks real clients. Reviewing a 2,000-line spec diff
by hand is error-prone, and most teams only discover the breakage from support
tickets. **Aegis turns "did this spec change break anyone?" into an automated,
deterministic check.**

## What counts as breaking

| Code | Severity | Meaning |
|---|---|---|
| `PATH_REMOVED` | error | An entire path was deleted |
| `METHOD_REMOVED` | error | An HTTP operation was deleted |
| `PARAMETER_REMOVED` | error | A request parameter was deleted |
| `PARAMETER_BECAME_REQUIRED` | error | An optional parameter became required |
| `PARAMETER_RELAXED` | info | A required parameter became optional (additive) |
| `REQUEST_BODY_REMOVED` | error | The request body was deleted |
| `REQUEST_BODY_BECAME_REQUIRED` | error | The request body became mandatory |
| `RESPONSE_REMOVED` | error | A documented status code disappeared |
| `SCHEMA_PROPERTY_REMOVED` | error | A field was deleted from a schema |
| `FIELD_BECAME_REQUIRED` | error | A field became required / a new required field appeared |
| `TYPE_CHANGED` | error | A field's type changed incompatibly |
| `TYPE_WIDENED` | info | A type was safely widened, e.g. `integer` → `number` |
| `ENUM_VALUE_REMOVED` | error | An allowed enum value was removed |

Local `$ref` pointers (e.g. `#/components/schemas/Order`) are resolved before
comparison, so component schemas are checked just like inline ones.

## Install

```bash
pip install -e .
# optional: YAML spec support
pip install -e ".[yaml]"
```

Requires Python 3.9+. Zero required runtime dependencies.

## Usage

```bash
# human-readable report
aegis diff examples/baseline.json examples/candidate.json

# CI gate: exit 1 if any breaking change is present
aegis diff old.json new.json --fail-on-breaking

# machine-readable output, e.g. for dashboards
aegis diff old.json new.json --format json --output aegis-report.json

# markdown, nice for PR comments
aegis diff old.json new.json --format markdown

# SARIF 2.1.0 for code-scanning / GitHub Advanced Security
aegis diff old.json new.json --format sarif --output aegis.sarif
```

Example output for the bundled specs:

```
Aegis API Contract Report
==============================================
7 breaking / 0 warning / 1 info  (8 total)

[x] PATH_REMOVED  ...
[x] TYPE_CHANGED  /orders::GET::response:200::field:id
      Type changed integer -> string
[x] ENUM_VALUE_REMOVED  /orders::GET::response:200
      Enum value 'closed' was removed
...
```

Exit codes:

| Code | Meaning |
|---|---|
| `0` | Comparison completed; no breaking changes (or gate not enabled) |
| `1` | Breaking changes found **and** `--fail-on-breaking` was set |
| `2` | Input/usage error (missing file, bad spec, unknown command) |

## CI integration

```yaml
- name: Guard API contract
  run: aegis diff specs/production.yaml specs/pr.yaml --fail-on-breaking
```

A ready-to-use GitHub Actions workflow lives at `.github/workflows/ci.yml`.

## Development

```bash
pip install -e ".[dev]"
python -m pytest -q
python -m aegis diff examples/baseline.json examples/candidate.json
```

## Roadmap

- [ ] Additional checkers: header/query parameter constraints, `minLength`/`maxLength`, `format`
- [ ] Config file to ignore selected changes with justification
- [x] SARIF reporter for GitHub code-scanning integration
- [ ] OpenAPI 2.0 (Swagger) support

## License

MIT — see [LICENSE](LICENSE).
