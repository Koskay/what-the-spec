"""Compare declared body fields and locate examples affected by each change."""

import json
import re
from dataclasses import dataclass, field
from urllib.parse import unquote


ALL_TYPES = frozenset(("array", "boolean", "integer", "null", "number", "object", "string"))
MISSING = object()
MAP_VALUE = object()


def enum_key(value):
    # JSON Schema compares numbers by value and distinguishes booleans from numbers.
    def normalize(item):
        if isinstance(item, float) and item.is_integer():
            return int(item)
        if isinstance(item, list):
            return [normalize(child) for child in item]
        if isinstance(item, dict):
            return {k: normalize(v) for k, v in item.items()}
        return item

    return json.dumps(normalize(value), sort_keys=True, ensure_ascii=False, allow_nan=False)


@dataclass
class Shape:
    types: frozenset = ALL_TYPES
    properties: dict = field(default_factory=dict)
    required: frozenset = frozenset()
    items: "Shape" = None
    hidden: bool = False
    closed: bool = False
    conditional: frozenset = frozenset()
    values: "Shape" = None
    has_patterns: bool = False
    choices: frozenset = None  # Encoded JSON values; None means unrestricted.

    def visible_property(self, name):
        child = self.properties.get(name)
        if child is None:
            return Shape() if name in self.required else None
        return None if child.hidden else child


def combine(shapes, alternatives=False):
    """Project common type and presence rules without picking a polymorphic branch."""
    if len(shapes) == 1:
        return shapes[0]
    types = [s.types for s in shapes]
    allowed = frozenset.union(*types) if alternatives else frozenset.intersection(*types)
    objects = [s for s in shapes if "object" in s.types]
    required = [s.required for s in objects] or [frozenset()]
    presence = frozenset.intersection(*required) if alternatives else frozenset.union(*required)
    props = {}
    conditional = {name for s in objects for name in s.conditional}
    for name in sorted({key for s in objects for key in s.properties}):
        members = [s.properties[name] for s in objects if name in s.properties]
        props[name] = combine(members, alternatives)
        if alternatives and (len(members) != len(objects) or any(m != members[0] for m in members[1:])
                             or any(name in s.required for s in objects) != (name in presence)):
            conditional.add(name)
    arrays = [s for s in shapes if "array" in s.types]
    items = [s.items for s in arrays if s.items is not None]
    if alternatives and items and len(items) < len(arrays):
        items.append(Shape())
    values = [s.values for s in objects if s.values is not None]
    if alternatives and values and any(s.values is None and not s.closed for s in objects):
        values.append(Shape())
    aggregate = all if alternatives else any
    bounded = [s.choices for s in shapes if s.choices is not None]
    choices = None
    if bounded and (not alternatives or len(bounded) == len(shapes)):
        choices = (frozenset.union if alternatives else frozenset.intersection)(*bounded)
    return Shape(allowed, props, presence, combine(items, alternatives) if items else None,
                 hidden=aggregate(s.hidden for s in shapes),
                 closed=bool(objects) and aggregate(s.closed for s in objects),
                 conditional=frozenset(conditional),
                 values=combine(values, alternatives) if values else None,
                 has_patterns=any(s.has_patterns for s in objects), choices=choices)


def shape(contract, schema, direction, seen=()):
    if not isinstance(schema, dict):
        return Shape(frozenset() if schema is False else ALL_TYPES)
    kind = schema.get("type")
    types = {kind} if isinstance(kind, str) else set(kind or ALL_TYPES)
    if "number" in types:
        types.add("integer")
    if schema.get("nullable"):
        types.add("null")
    node = Shape(frozenset(types), required=frozenset(schema.get("required", [])),
                 hidden=bool(schema.get("readOnly" if direction == "request" else "writeOnly")),
                 closed=schema.get("additionalProperties") is False)
    if "enum" in schema:
        node.choices = frozenset(enum_key(value) for value in schema["enum"])
    if "const" in schema:
        literal = frozenset([enum_key(schema["const"])])
        node.choices = literal if node.choices is None else literal & node.choices
    node.properties = {name: shape(contract, child, direction, seen)
                       for name, child in schema.get("properties", {}).items()}
    if "items" in schema:
        node.items = shape(contract, schema["items"], direction, seen)
    node.has_patterns = bool(schema.get("patternProperties"))
    if isinstance(schema.get("additionalProperties"), dict):
        node.values = shape(contract, schema["additionalProperties"], direction, seen)
    layers = [node]
    ref = schema.get("$ref")
    if ref and ref not in seen:
        layers.append(shape(contract, contract.target(ref), direction, (*seen, ref)))
    layers.extend(shape(contract, child, direction, seen) for child in schema.get("allOf", []))
    for keyword in ("anyOf", "oneOf"):
        if schema.get(keyword):
            layers.append(combine([shape(contract, child, direction, seen) for child in schema[keyword]], True))
    return combine(layers)


def type_names(types):
    if types == ALL_TYPES:
        return ["any"]
    if not types:
        return ["never"]
    return sorted(types - {"integer"} if "number" in types else types)


def field_path(tokens):
    label = "$"
    for name in tokens:
        if name is None:
            label += "[]"
        elif name is MAP_VALUE:
            label += ".*"
        elif re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
            label += "." + name
        else:
            label += "[" + json.dumps(name, ensure_ascii=False) + "]"
    return label


def values_at(body, path):
    """Missing is meaningful only inside an object that actually exists."""
    nodes = [body]
    for name in path:
        if name is None:
            nodes = [item for node in nodes if isinstance(node, list) for item in node]
        elif name is MAP_VALUE:
            nodes = [item for node in nodes if isinstance(node, dict) for item in node.values()]
        else:
            nodes = [node.get(name, MISSING) for node in nodes if isinstance(node, dict)]
    return nodes


def json_type(value):
    if isinstance(value, float):
        return "integer" if value.is_integer() else "number"
    return {dict: "object", list: "array", str: "string", bool: "boolean", int: "integer",
            type(None): "null"}[type(value)]


def matches_field(node, value):
    if json_type(value) not in node.types:
        return False
    if node.choices is not None and enum_key(value) not in node.choices:
        return False
    if isinstance(value, dict):
        for name in node.required - value.keys():
            child = node.properties.get(name)
            if child is None or not child.hidden:
                return False
        if node.values and not node.properties and not node.has_patterns:
            return all(matches_field(node.values, item) for item in value.values())
        return all(matches_field(node.properties[k], v) for k, v in value.items()
                   if k in node.properties and k not in node.conditional and not node.properties[k].hidden)
    if isinstance(value, list) and node.items is not None:
        return all(matches_field(node.items, item) for item in value)
    return True


@dataclass
class Change:
    kind: str
    path: tuple
    old: Shape
    new: Shape
    was_required: bool
    required: bool
    was_closed: bool
    variant: bool

    def affects(self, body, error_request):
        if self.variant:
            return False
        for value in values_at(body, self.path):
            if self.kind == "field_enum_changed":
                if value is not MISSING:
                    token = enum_key(value)
                    before = self.old.choices is None or token in self.old.choices
                    after = self.new.choices is None or token in self.new.choices
                    if before != after and (not after or error_request):
                        return True
                continue
            if value is MISSING:
                if self.kind == "field_type_changed":
                    continue
                if (self.required and not self.was_required) or (error_request and self.was_required and not self.required):
                    return True
            elif self.new is None:
                return True
            elif self.old is None:
                valid = matches_field(self.new, value)
                if not valid or (self.was_closed and error_request):
                    return True
            elif self.kind == "field_type_changed":
                accepted_now = json_type(value) in self.new.types
                accepted_before = json_type(value) in self.old.types
                if accepted_before != accepted_now and (not accepted_now or error_request):
                    return True
        return False


def compare(old, new, path=(), was_required=False, required=False, was_closed=False, variant=False):
    args = (path, old, new, was_required, required, was_closed, variant)
    if old is None or new is None:
        if old is not new:
            yield Change("field_added" if old is None else "field_removed", *args)
        return
    if old.types != new.types:
        yield Change("field_type_changed", *args)
    if old.choices != new.choices:
        yield Change("field_enum_changed", *args)
    if was_required != required:
        yield Change("field_required_changed", *args)
    for name in sorted(old.properties.keys() | new.properties.keys() | old.required | new.required):
        before = old.visible_property(name)
        after = new.visible_property(name)
        conditional = variant or name in old.conditional or name in new.conditional
        yield from compare(before, after, (*path, name), was_required=before is not None and name in old.required,
                           required=after is not None and name in new.required, was_closed=old.closed, variant=conditional)
    if (old.items or new.items) and "array" in old.types and "array" in new.types:
        yield from compare(old.items or Shape(), new.items or Shape(), (*path, None), variant=variant)
    if (old.values or new.values) and not (old.properties or new.properties or old.has_patterns or new.has_patterns):
        if "object" in old.types and "object" in new.types:
            yield from compare(old.values or Shape(), new.values or Shape(), (*path, MAP_VALUE), variant=variant)


def body_schemas(contract, operation):
    body = contract.object(operation.get("requestBody", {}))
    for mime, media in body.get("content", {}).items():
        yield ("request", "", mime), media.get("schema")
    for status, raw in operation.get("responses", {}).items():
        if str(status).startswith("x-"):
            continue
        for mime, media in contract.object(raw).get("content", {}).items():
            yield ("response", str(status), mime), media.get("schema")


def example_scope(direction, status, response_media, content_type, scopes):
    """Match the content type of a transcript to the corresponding OpenAPI body."""
    status = status if direction == "response" else ""
    candidates = [m for d, s, m in scopes if (d, s) == (direction, status)]
    if direction == "response":
        candidates = [response_media] if response_media in candidates else []
    if not content_type and len(candidates) == 1:
        content_type = candidates[0]
    mime = content_type.partition(";")[0].strip().lower()
    if not mime.endswith(("/json", "+json")):
        return None
    media_range = mime.split("/", 1)[0] + "/*"
    for match in (content_type.lower(), mime, media_range, "*/*"):
        for candidate in candidates:
            if candidate.strip().lower() == match:
                return direction, status, candidate
    return None


def body_examples(operation, scopes):
    result = {}
    for outcome in operation["outcomes"]:
        status, encoded_media, *_ = outcome["id"].split("/")
        error_status = status.startswith(("4", "5"))
        if status == "default":
            response = outcome.get("card", {}).get("response", {}).get("text") or outcome.get("response", "")
            error_status = bool(re.match(r"HTTP/\S+ [45]\d{2}\b", response))
        for direction in ("request", "response"):
            card = outcome.get("card", {}).get(direction, {})
            messages = [outcome.get(direction), card.get("text")]
            for message in dict.fromkeys(filter(None, messages)):
                headers, _, body = message.replace("\r\n", "\n").partition("\n\n")
                if not body:
                    continue
                content_type = next((line.split(":", 1)[1].strip()
                                     for line in headers.splitlines()[1:] if line.lower().startswith("content-type:")), "")
                scope = example_scope(direction, status, unquote(encoded_media), content_type, scopes)
                if scope is None:
                    continue
                try:
                    value = json.loads(body)
                except ValueError:
                    continue
                error_request = direction == "request" and error_status
                result.setdefault(scope, []).append((outcome, value, error_request))
    return result


def changed_fields(key, operation, current, previous, contract, reviewed):
    schemas = dict(body_schemas(contract, current))
    original = dict(body_schemas(reviewed, previous))
    examples = None
    for scope in sorted(schemas.keys() & original.keys()):
        direction, status, mime = scope
        old = shape(reviewed, original[scope], direction)
        new = shape(contract, schemas[scope], direction)
        for change in compare(old, new):
            if (change.kind == "field_enum_changed" and change.path == ("code",) and direction == "response"
                    and (status.startswith(("4", "5")) or status == "default")
                    and change.old.choices is not None and change.new.choices is not None
                    and change.new.choices < change.old.choices
                    and all(isinstance(json.loads(v), str) for v in change.old.choices - change.new.choices)):
                continue  # removed_error_code also retains examples lost since acceptance.
            if examples is None:
                examples = body_examples(operation, schemas)
            affected = {o["id"]: o["title"] for o, body, error_request in examples.get(scope, [])
                        if change.affects(body, error_request)}
            finding = {"operation": key, "kind": change.kind, "direction": direction, "media_type": mime,
                       "field": field_path(change.path), "examples": [
                           {"id": example_id, "title": title} for example_id, title in sorted(affected.items())]}
            for label, node, required in (("before", change.old, change.was_required),
                                          ("after", change.new, change.required)):
                state = None if node is None else {"types": type_names(node.types)}
                if change.kind == "field_enum_changed":
                    state["enum"] = None if node.choices is None else [json.loads(v) for v in sorted(node.choices)]
                if state is not None and change.path and isinstance(change.path[-1], str):
                    state["required"] = required
                finding[label] = state
            if status:
                finding["status"] = status
            yield finding
