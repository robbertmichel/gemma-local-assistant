"""Checks for tool definitions and model supplied arguments."""

import json
import asyncio

from jsonschema import Draft202012Validator


def lint_tools(tools):
    """Return actionable errors in the MCP tools offered to Gemma."""
    errors = []
    seen = set()
    for tool in tools:
        name = tool.name
        if name in seen:
            errors.append(f"{name}: duplicate tool name")
        seen.add(name)
        if not (tool.description or "").strip():
            errors.append(f"{name}: missing description")
        schema = tool.inputSchema
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as exc:
            errors.append(f"{name}: invalid input schema: {exc.message if hasattr(exc, 'message') else exc}")
            continue
        if schema.get("type") != "object":
            errors.append(f"{name}: input schema must be an object")
        properties = schema.get("properties", {})
        for field in schema.get("required", []):
            if field not in properties:
                errors.append(f"{name}: required field {field} is not defined")
        for field, definition in properties.items():
            if not (definition.get("description") or "").strip():
                errors.append(f"{name}.{field}: missing parameter description")
    return errors


def validate_call(name, arguments, schemas):
    """Return parsed arguments or an error Gemma can use to repair its call."""
    if name not in schemas:
        return None, f"Unknown tool: {name}"
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON arguments: {exc.msg}"
    if not isinstance(arguments, dict):
        return None, "Tool arguments must be a JSON object"
    schema = schemas[name]
    unknown = set(arguments) - set(schema.get("properties", {}))
    if unknown:
        return None, "Unknown argument(s): " + ", ".join(sorted(unknown))
    errors = sorted(Draft202012Validator(schema).iter_errors(arguments), key=lambda error: list(map(str, error.path)))
    if errors:
        error = errors[0]
        location = ".".join(map(str, error.path)) or "arguments"
        return None, f"{location}: {error.message}"
    return arguments, None


async def _lint_local_servers():
    from web.excel_mcp_server import mcp as excel
    from web.document_search_mcp_server import mcp as documents
    from web.gemma_helper_mcp_server import mcp as helper

    issues = []
    for label, server in (("Excel", excel), ("Documents", documents), ("Gemma Helper", helper)):
        issues.extend(f"{label}: {issue}" for issue in lint_tools(await server.list_tools()))
    return issues


if __name__ == "__main__":
    import sys

    problems = asyncio.run(_lint_local_servers())
    for problem in problems:
        print(problem)
    if not problems:
        print("MCP tool schemas: OK")
    sys.exit(bool(problems))
