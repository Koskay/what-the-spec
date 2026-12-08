"""Translate a bundled OpenAPI 3 contract into the offline reference view."""

import json
import re
from http import HTTPStatus
from urllib.parse import quote, unquote

METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "trace")


def pretty(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)


class Contract:
    def __init__(self, document):
        self.document = document

    def target(self, ref):
        if not isinstance(ref, str) or not ref.startswith("#/"):
            raise ValueError(f"Bundle references into one OpenAPI document before building: {ref}")
        node = self.document
        try:
            for part in unquote(ref[2:]).split("/"):
                key = part.replace("~1", "/").replace("~0", "~")
                node = node[int(key)] if isinstance(node, list) else node[key]
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Unresolved OpenAPI reference: {ref}") from error
        return node

    def object(self, obj, seen=()):
        """Dereference an OpenAPI object (parameter, response, example, etc.)."""
        if not isinstance(obj, dict):
            raise ValueError("Expected an OpenAPI object")
        if "$ref" not in obj:
            return obj
        ref = obj["$ref"]
        if ref in seen:
            raise ValueError(f"Circular OpenAPI object reference: {ref}")
        target = self.object(self.target(ref), (*seen, ref))
        return {**target, **{k: v for k, v in obj.items() if k != "$ref"}}

    def schema_parts(self, schema, seen=()):
        """Visit alternatives and referenced schemas without flattening constraints."""
        if not isinstance(schema, dict):
            return
        yield schema
        ref = schema.get("$ref")
        if ref and ref not in seen:
            yield from self.schema_parts(self.target(ref), (*seen, ref))
        for key in ("allOf", "oneOf", "anyOf"):
            for part in schema.get(key, []):
                yield from self.schema_parts(part, seen)

    def references(self, value):
        """Collect each reachable local reference once, without interpreting example data."""
        models = {}
        def collect(node, named_map=False):
            if isinstance(node, list):
                for item in node:
                    collect(item)
            elif isinstance(node, dict):
                for key, child in node.items():
                    if named_map:
                        collect(child)
                    elif key == "$ref" and isinstance(child, str):
                        if child not in models:
                            models[child] = self.target(child)
                            collect(models[child])
                    elif key == "examples":
                        if isinstance(child, dict):
                            collect(child, named_map=True)
                    elif key in ("properties", "patternProperties", "dependentSchemas", "$defs", "definitions",
                                 "responses", "content", "headers", "callbacks", "links", "encoding"):
                        collect(child, named_map=True)
                    elif key not in ("example", "value", "const", "enum", "default") and not str(key).startswith("x-"):
                        collect(child)
        collect(value)
        return models

    def definition(self, value):
        models = self.references(value)
        return "\n\n".join([pretty(value), *(f"{ref}\n{pretty(models[ref])}" for ref in sorted(models))])

    def type_label(self, schema, seen=()):
        if schema is None:
            return "Schema not specified"
        if schema is False:
            return "No value allowed"
        if schema is True or not schema:
            return "Any type"
        ref = schema.get("$ref")
        if ref:
            name = unquote(ref.rsplit("/", 1)[-1]).replace("~1", "/").replace("~0", "~")
            if ref in seen:
                return name
            return f"{name} ({self.type_label(self.target(ref), (*seen, ref))})"
        kind = schema.get("type")
        parts = [" | ".join(kind) if isinstance(kind, list) else kind] if kind else []
        if kind == "array" and "items" in schema:
            parts = [f"array of {self.type_label(schema['items'], seen)}"]
        if kind == "object" and isinstance(schema.get("additionalProperties"), dict):
            parts.append("additional values: " + self.type_label(schema["additionalProperties"], seen))
        for key in ("oneOf", "anyOf", "allOf"):
            if key in schema:
                labels = ", ".join(self.type_label(item, seen) for item in schema[key])
                parts.append(f"{key}({labels})")
        if "format" in schema:
            parts.append(schema["format"])
        if "const" in schema:
            parts.append("const " + json.dumps(schema["const"], ensure_ascii=False))
        if "enum" in schema:
            parts.append("enum " + json.dumps(schema["enum"], ensure_ascii=False))
        if schema.get("nullable") and kind:
            parts.append("nullable")
        return " · ".join(parts) or "Type unspecified"

    def fields(self, schema, direction, prefix="", seen=()):
        """List direct properties and array item fields. Keep branches distinct in the source."""
        if not isinstance(schema, dict):
            return
        ref = schema.get("$ref")
        if ref and ref not in seen:
            yield from self.fields(self.target(ref), direction, prefix, (*seen, ref))
        if schema.get("type") == "array":
            yield from self.fields(schema.get("items"), direction, prefix + "[].", seen)
        for name, field in sorted(schema.get("properties", {}).items()):
            flags = []
            if isinstance(field, dict):
                flags.extend(label for key, label in (("readOnly", "read-only"), ("writeOnly", "write-only"))
                             if field.get(key))
            other_direction = "read-only" if direction == "request" else "write-only"
            if name in schema.get("required", []) and other_direction not in flags:
                flags.insert(0, "required")
            yield {"name": prefix + name, "type": self.type_label(field), "flags": ", ".join(flags)}

    def media_section(self, mime, media, direction, required=False):
        schema = media.get("schema")
        return {"label": mime, "type": self.type_label(schema),
                "flags": "required body" if required else "", "fields": list(self.fields(schema, direction))}

    def operation_parameters(self, operation, path_parameters):
        parameters = {}
        for raw in [*path_parameters, *operation.get("parameters", [])]:
            parameter = self.object(raw)
            parameters[parameter["in"], parameter["name"]] = parameter
        return parameters

    def parameter_field(self, name, parameter):
        if "content" in parameter:
            kind = ", ".join(f"{mime} · {self.type_label(media.get('schema'))}"
                             for mime, media in sorted(parameter["content"].items()))
        else:
            kind = self.type_label(parameter.get("schema"))
        required = parameter.get("required") or parameter.get("in") == "path"
        return {"name": name, "type": kind, "flags": "required" if required else ""}

    def examples(self, media):
        for name, example in sorted(media.get("examples", {}).items()):
            yield name, self.object(example)
        if "example" in media:
            yield None, {"value": media["example"]}
        elif not media.get("examples"):
            for schema in self.schema_parts(media.get("schema")):
                values = schema.get("examples", [])
                if "example" in schema:
                    values = [schema["example"]]
                for value in values:
                    yield None, {"value": value}
                if values:
                    break

    def error_codes(self, schema):
        codes = set()
        for part in self.schema_parts(schema):
            for prop in self.schema_parts(part.get("properties", {}).get("code")):
                codes.update(v for v in prop.get("enum", []) if isinstance(v, str))
                if isinstance(prop.get("const"), str):
                    codes.add(prop["const"])
        return codes


def wire_body(value, mime):
    if mime.split(";", 1)[0].endswith(("/json", "+json")) or not isinstance(value, str):
        return pretty(value)
    return value


def request_example(method, path, request_media, name, example):
    """Pair named samples only by a shared key in an unambiguous request media type."""
    media_types = [mt for mt, media in request_media.items() if name in media.get("examples", {})]
    path_values = example.get("x-path-parameters", {})
    for key, value in path_values.items():
        path = path.replace("{" + key + "}", quote(str(value), safe=""))
    start = f"{method} {path}"
    if not request_media:
        return start if path_values else None
    if len(media_types) == 1:
        mime = media_types[0]
    elif len(request_media) == 1 and ("x-invalid-request" in example or "x-request-bytes-hex" in example):
        mime = next(iter(request_media))
    else:
        return None
    if "x-request-bytes-hex" in example:
        raw = bytes.fromhex(example["x-request-bytes-hex"])
        try:
            body = raw.decode("utf-8")
        except UnicodeDecodeError:
            body = "[body shown in hex] " + raw.hex(" ")
    elif "x-invalid-request" in example:
        body = wire_body(example["x-invalid-request"], mime)
    else:
        sample = request_media[mime]["examples"][name]
        if "value" not in sample:
            return None
        body = wire_body(sample["value"], mime)
    return f"{start}\nContent-Type: {mime}\n\n{body}"


def panel_contract(contract, title, fragment, sections):
    overview = [title]
    for section in sections:
        overview.append(" · ".join(filter(None, (section["label"], section.get("type"), section.get("flags")))))
        for field in section.get("fields", []):
            flags = f" · {field['flags']}" if field["flags"] else ""
            overview.append(f"  {field['name']}: {field['type']}{flags}")
    return {"summary": "\n".join(overview), "definition": contract.definition(fragment) if fragment else "",
            "sections": sections}


def response_cases(contract, method, path, status, response, request_media):
    description = response.get("description", "")
    try:
        reason = HTTPStatus(int(status)).phrase
    except ValueError:
        reason = ""
    for mime, media in sorted((response.get("content") or {"": {}}).items()):
        base = {k: v for k, v in response.items() if k != "content"}
        sections = []
        if response.get("headers"):
            fields = [contract.parameter_field(name, contract.object(header))
                      for name, header in sorted(response["headers"].items())]
            sections.append({"label": "Headers", "fields": fields})
        if mime:
            base["content"] = {mime: {k: v for k, v in media.items() if k not in ("examples", "example")}}
            sections.append(contract.media_section(mime, media, "response"))
        else:
            sections.append({"label": "No response body declared in OpenAPI."})
        status_line = f"{status} {reason}".rstrip()
        prefix = f"{status}/{quote(mime, safe='')}"
        common = {"status": status, "response_contract": panel_contract(contract, status_line, base, sections)}
        covered = set()
        found = False
        for number, (name, sample) in enumerate(contract.examples(media)):
            found = True
            value = sample.get("value")
            code = value.get("code") if isinstance(value, dict) else None
            if not isinstance(code, str):
                code = None
            if code is not None:
                covered.add(code)
            case = {**common, "id": f"{prefix}/example/{quote(name, safe='')}" if name is not None else f"{prefix}/value/{number}",
                    "title": sample.get("summary") or code or name or description or status,
                    "description": sample.get("description") or description}
            if "value" in sample:
                status_line = f"HTTP/1.1 {status} {reason}".rstrip() if status.isdigit() else f"OpenAPI response {status}"
                case["response"] = f"{status_line}\nContent-Type: {mime}\n\n{wire_body(value, mime)}"
                case["example_kind"] = "openapi"
            elif "externalValue" in sample:
                case["description"] += "\nExternal example: " + sample["externalValue"]
            req = request_example(method, path, request_media, name, sample)
            if req:
                case["request"] = req
            yield case
        if status.startswith(("4", "5")) or status == "default":
            for code in sorted(contract.error_codes(media.get("schema")) - covered):
                found = True
                yield {**common, "id": f"{prefix}/code/{quote(code, safe='')}", "title": code,
                       "description": description}
        if not found:
            yield {**common, "id": prefix, "title": description or reason or status}


def operation_card(contract, method, path, op, path_parameters):
    key = f"{method} {path}"
    parameters = contract.operation_parameters(op, path_parameters)
    body = contract.object(op.get("requestBody", {}))
    request = {}
    sections = []
    if parameters:
        request["parameters"] = [parameters[k] for k in sorted(parameters)]
        fields = [contract.parameter_field(f"{p['in']} · {p['name']}", p) for p in request["parameters"]]
        sections.append({"label": "Parameters", "fields": fields})
    if body:
        request["requestBody"] = body
    request_media = {}
    for mime, media in body.get("content", {}).items():
        request_media[mime] = {**media, "examples": {k: contract.object(v) for k, v in media.get("examples", {}).items()}}
    for mime in sorted(request_media):
        sections.append(contract.media_section(mime, request_media[mime], "request", body.get("required", False)))
    if not sections:
        sections.append({"label": "No request parameters or body declared in OpenAPI."})
    outcomes = []
    for raw_status, response in sorted(op.get("responses", {}).items(), key=lambda item: str(item[0])):
        status = str(raw_status)
        if status.startswith("x-"):
            continue
        if not re.fullmatch(r"[1-5](?:[0-9]{2}|XX)|default", status):
            raise ValueError(f"{key}: invalid response status {status!r}")
        response = contract.object(response)
        outcomes.extend(response_cases(contract, method, path, status, response, request_media))
    group = next(iter(op.get("tags", [])), None) or path.strip("/").split("/")[0] or "Other operations"
    return {"method": method, "path": path, "group": group, "title": op.get("summary") or key,
            "summary": op.get("description", ""), "request_contract": panel_contract(contract, key, request, sections),
            "outcomes": outcomes}


def from_openapi(document):
    if not isinstance(document, dict) or not re.fullmatch(r"3\.[01]\.\d+(?:[-+].*)?", str(document.get("openapi", ""))):
        raise ValueError("Expected an OpenAPI 3.0 or 3.1 document")
    paths = document.get("paths")
    if not isinstance(paths, dict):
        raise ValueError("OpenAPI paths must be an object")
    contract = Contract(document)
    operations = []
    for path, raw in sorted(paths.items()):
        if path.startswith("x-"):
            continue
        item = contract.object(raw)
        for method in METHODS:
            if method in item:
                operations.append(operation_card(contract, method.upper(), path, item[method], item.get("parameters", [])))
    return {"title": document.get("info", {}).get("title"), "operations": operations}
