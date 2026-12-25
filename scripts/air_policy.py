"""Compile and apply bounded scalar policy edits using the unchanged AIR validator."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_AIR = ROOT / "src/AIRSharp.Cli/bin/Release/net10.0/air.exe"
MAX_BYTES = 256 * 1024
MAX_DEPTH = 32
MAX_NODES = 512
MAX_VALUES = 32
OPS = {"add": 2, "sub": 2, "mul": 2, "eq": 2, "lt": 2, "le": 2, "if": 3}


class PolicyError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def read_limited(path):
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise PolicyError("POL1001", "Input exceeds the document byte limit.")
    return data


def unique_properties(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise PolicyError("POL1001", f"Duplicate property {key!r}.")
        value[key] = item
    return value


def parse_json(data):
    if len(data) > MAX_BYTES:
        raise PolicyError("POL1001", "Input exceeds the document byte limit.")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique_properties)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise PolicyError("POL1001", "Invalid UTF-8 JSON.") from error


def require_keys(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise PolicyError("POL1001", "Unexpected or missing document properties.")


def scalar(value):
    return type(value) is bool or type(value) is int and -(2**31) <= value < 2**31


def read_values(values):
    if not isinstance(values, dict) or len(values) > MAX_VALUES:
        raise PolicyError("POL1002", "Expected a bounded object of policy constants.")
    if any(not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", key) or not scalar(value)
           for key, value in values.items()):
        raise PolicyError("POL1002", "Expected named i32 or bool policy constants.")
    return values


def parse_policy(data):
    policy = parse_json(data)
    require_keys(policy, ("version", "literals", "body"))
    if type(policy["version"]) is not int or policy["version"] != 1 or not isinstance(policy["body"], str):
        raise PolicyError("POL1001", "Expected policy version 1 and an expression body.")
    read_values(policy["literals"])
    return policy


def lower_expression(expression, literals, arguments, functions):
    """Convert a closed, bounded prefix tree to the existing AIR JSON node structure."""
    tokens = iter(re.findall(r"[^\s()]+|[()]", expression))
    used = set()
    count = 0

    def constant(node, value):
        return dict(id=node, op="const", type="bool" if type(value) is bool else "i32", value=value)

    def parse(depth):
        nonlocal count
        count += 1
        if depth > MAX_DEPTH or count > MAX_NODES:
            raise PolicyError("POL1003", "Expression depth or node count exceeded.")
        node = f"n{count}"
        token = next(tokens, None)
        if token == "(":
            op = next(tokens, None)
            if op in OPS:
                length = OPS[op]
            elif op in functions:
                length = functions[op]
            else:
                raise PolicyError("POL1003", "Unknown expression operator or library call.")
            operands = [parse(depth + 1) for _ in range(length)]
            if next(tokens, None) != ")":
                raise PolicyError("POL1003", "Incorrect expression arity.")
            if op in functions:
                return dict(id=node, op="call", function=op, args=operands)
            if op == "if":
                return dict(id=node, op=op, condition=operands[0], then=operands[1], **{"else": operands[2]})
            return dict(id=node, op=op, left=operands[0], right=operands[1])
        if token in arguments:
            return dict(id=node, op="arg", parameter=token)
        if token in ("true", "false"):
            return constant(node, token == "true")
        if token and token.startswith("$") and token[1:] in literals:
            name = token[1:]
            used.add(name)
            return constant(node, literals[name])
        if token and re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})", token) and scalar(int(token)):
            return constant(node, int(token))
        raise PolicyError("POL1003", "Unknown expression atom.")

    body = parse(1)
    if next(tokens, None) is not None:
        raise PolicyError("POL1003", "Trailing expression input.")
    if used != set(literals):
        raise PolicyError("POL1003", "Every policy constant must be referenced.")
    return body


def lower_policy(policy, contract, library, entry):
    """Make AIR JSON. Contract approval and semantic validation still run on this document."""
    try:
        matches = [f for f in contract["functions"] if f["id"] == entry]
        if len(matches) != 1:
            raise PolicyError("POL1004", "Entry must name one approved function.")
        definition = matches[0]
        shared = library["functions"] if library else []
        if library and (library["schemaVersion"] != "0.1" or library.get("references") or
                        set(library) != {"schemaVersion", "moduleId", "functions"}):
            raise PolicyError("POL1004", "Only a closed AIR 0.1 library is supported.")
        calls = {fn["id"]: len(fn["parameters"]) for fn in shared}
        if len(calls) != len(shared) or any(name in OPS or name == entry for name in calls):
            raise PolicyError("POL1004", "Conflicting library function IDs.")
        body = lower_expression(policy["body"], policy["literals"],
                                {p["id"] for p in definition["parameters"]}, calls)
        function = {k: definition[k] for k in ("id", "name", "parameters", "returns", "effects")}
        function.update(failures=definition["allowedFailures"], body=body)
        return dict(schemaVersion="0.1", moduleId=contract["moduleId"], functions=[function, *shared])
    except (TypeError, KeyError, ValueError) as error:
        if isinstance(error, PolicyError):
            raise
        raise PolicyError("POL1004", "Invalid approved contract or library.") from error


def authorize(base, names):
    policy = parse_policy(base)
    if not names or not set(names).issubset(policy["literals"]):
        raise PolicyError("POL2001", "Authorization requires existing policy names.")
    return dict(baseSha256=digest(base), editable={name: policy["literals"][name] for name in names})


def apply_patch(base, patch, authorization):
    require_keys(authorization, ("baseSha256", "editable"))
    require_keys(patch, ("set",))
    if digest(base) != authorization["baseSha256"]:
        raise PolicyError("POL2002", "Approval is stale for these source bytes.")
    policy = parse_policy(base)
    allowed = read_values(authorization["editable"])
    edit = read_values(patch["set"])
    if not allowed or set(edit) != set(allowed):
        raise PolicyError("POL2001", "Patch names must match the trusted edit authorization.")
    initial = policy["literals"]
    for key, old in allowed.items():
        if key not in initial or type(old) is not type(initial[key]) or old != initial[key]:
            raise PolicyError("POL2002", "The approved old policy value did not match.")
        if type(edit[key]) is not type(old):
            raise PolicyError("POL2003", "A policy value cannot change type.")
    return {**policy, "literals": {**initial, **edit}}


def checked_read(path, expected):
    data = read_limited(path)
    if expected is None or digest(data) != expected:
        raise PolicyError("POL2002", "Trusted file SHA-256 is absent or does not match.")
    return data


def validate_document(document, contract, expected_hash, air):
    with tempfile.TemporaryDirectory(prefix="airsharp-policy-") as directory:
        candidate = Path(directory) / "candidate.air.json"
        candidate.write_bytes(json_bytes(document))
        run = subprocess.run([str(air), "validate", str(candidate), "--contract", str(contract),
                              "--approved-sha256", expected_hash, "--json"], cwd=ROOT,
                             capture_output=True, encoding="utf-8", errors="replace", timeout=90)
    try:
        value = json.loads(run.stdout)
    except ValueError:
        value = {}
    if run.returncode or value.get("status") != "ok":
        first = next(iter(value.get("diagnostics", [])), {})
        code = first.get("code", "POL3001")
        where = first.get("path", "")
        raise PolicyError(code, f"Existing AIR validation failed {where}".rstrip())
    return value


def publish(path, data):
    # A hard link publishes complete bytes atomically and refuses an existing destination.
    with tempfile.TemporaryDirectory(prefix=".air-policy-", dir=path.parent) as directory:
        pending = Path(directory) / "candidate"
        pending.write_bytes(data)
        try:
            os.link(pending, path)
        except FileExistsError as error:
            raise PolicyError("POL2004", "Output already exists.") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["inspect", "emit", "apply"])
    parser.add_argument("source", type=Path)
    parser.add_argument("--allow", action="append", default=[])
    parser.add_argument("--entry")
    parser.add_argument("--contract", type=Path)
    parser.add_argument("--contract-sha256")
    parser.add_argument("--library", type=Path)
    parser.add_argument("--library-sha256")
    parser.add_argument("--patch", type=Path)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--authorization-sha256")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--air", type=Path, default=DEFAULT_AIR)
    args = parser.parse_args()
    try:
        base = read_limited(args.source)
        if args.operation == "inspect":
            print(json.dumps(authorize(base, args.allow), ensure_ascii=False))
            return 0
        if not args.contract or not args.entry or not args.out:
            parser.error("emit/apply require --entry, --contract and --out.")
        contract = parse_json(checked_read(args.contract, args.contract_sha256))
        library = parse_json(checked_read(args.library, args.library_sha256)) if args.library else None
        policy = parse_policy(base)
        source = lower_policy(policy, contract, library, args.entry)
        contract_path = args.contract.resolve()
        if args.operation == "apply":
            if not args.patch or not args.authorization:
                parser.error("apply requires --patch and --authorization.")
            validate_document(source, contract_path, args.contract_sha256, args.air.resolve())
            authorization = parse_json(checked_read(args.authorization, args.authorization_sha256))
            policy = apply_patch(base, parse_json(read_limited(args.patch)), authorization)
            source = lower_policy(policy, contract, library, args.entry)
        probe = validate_document(source, contract_path, args.contract_sha256, args.air.resolve())
        if read_limited(args.source) != base:
            raise PolicyError("POL2002", "The baseline changed before publication.")
        emitted = json_bytes(policy if args.operation == "apply" else source)
        publish(args.out, emitted)
        print(json.dumps(dict(status="ok", baseSha256=digest(base), outputSha256=digest(emitted),
                              canonicalSha256=probe["ir"]["canonicalSha256"], acceptance="not-run")))
        return 0
    except (PolicyError, OSError, subprocess.TimeoutExpired) as error:
        print(json.dumps(dict(status="error", code=getattr(error, "code", "POL3001"), message=str(error))))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
