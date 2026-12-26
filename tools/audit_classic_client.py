"""Check the known Classic file command paths in archived Android base APKs, offline.

Supply an archive directory and the SDK Build Tools 35 dexdump executable. Requires
the repository's android-archives.json. Reads classes3.dex from hash-matched bases.
Matches the known command construction shapes, not arbitrary DEX implementations.
No app execution, BLE or network. Output contains method locators only.
"""

import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def operations(block):
    """Keep instruction text up to the first non-instruction line."""
    result = []
    for line in block.splitlines()[1:]:
        if b"|" not in line:
            break
        _, _, instruction = line.partition(b"|")
        result.append(instruction.partition(b": ")[2].partition(b" //")[0].decode("ascii", "replace"))
    return result


def methods_containing(dump, needle):
    """Find each matching method body and its code-item offset in dexdump -d output."""
    pos = 0
    while (hit := dump.find(needle, pos)) >= 0:
        start = dump.rfind(b" |[", 0, hit)
        end = dump.find(b"\n      catches", hit)
        require(0 <= start < hit < end, "Unexpected dexdump method boundaries")
        block = dump[start + 2:end]
        yield block.splitlines()[0].decode("ascii"), operations(block)
        pos = end


def typed_builder(ops):
    """Recognize a two-byte command built from a constant and a file type."""
    constants = [op for op in ops if op.startswith("const/4 ")]
    if constants not in (["const/4 v1, #int 2"], ["const/4 v1, #int 2", "const/4 v1, #int 1"]):
        return None
    prefix = ["new-instance", "const/4", "invoke-direct"]
    if len(constants) == 2:
        prefix.append("const/4")
    prefix += ["invoke-virtual", "iget-object", "invoke-virtual", "move-result",
               "invoke-virtual", "iget-object", "invoke-virtual", "move-result-object", "invoke-virtual"]
    if [op.split(" ")[0] for op in ops] != prefix:
        return None
    if not (ops[2].endswith(".<init>:(I)V") and ops[-9] == ops[-5] and ":(B)" in ops[-5]
            and ops[-7].endswith(":()B") and ops[-6] == "move-result v1"
            and ops[-3].endswith(":()[B") and ":([B)" in ops[-1]):
        return None
    return "select" if len(constants) == 1 else "count"


def command(ops):
    if typed := typed_builder(ops):
        return typed
    if len(ops) == 7 and ops[1:3] == ["const/4 v1, #int 1", "new-array v1, v1, [B"]:
        values = {op[8:10]: op[-1] for op in ops[3:5] if op.startswith("const/4 ")}
        if ops[5].startswith("aput-byte "):
            value, target, index = ops[5][10:].split(", ")
            if target == "v1" and values.get(index) == "0":
                return {"3": "stream", "4": "erase"}.get(values.get(value))
    if len(ops) == 10 and ops[1] == "const/4 v1, #int 2" and ops[3] == "const/4 v1, #int 0":
        if ops[4] == ops[5] and ":(B)" in ops[4] and ops[-3].endswith(":()[B"):
            return "open"
    if any("AtomicBoolean;.compareAndSet:(ZZ)Z" in op for op in ops) and ops[-3].endswith(":()[B"):
        return "close callback"
    return None


def inspect(dump):
    # Look for the same unindexed selector shape, independent of the obfuscated class name.
    matches = []
    for location, ops in methods_containing(dump, b":()[B // method@"):
        if len(ops) >= 12 and typed_builder(ops[:12]) == "select":
            matches.append((location, ops[11].split("}, ")[1]))
    require(len(matches) == 1, "Expected exactly one known file selector")
    selector, writer = matches[0]
    calls = {}
    for location, ops in methods_containing(dump, writer.encode()):
        for i, op in enumerate(ops):
            if op.startswith("invoke-") and op.endswith("}, " + writer):
                kind = command(ops[:i + 1])
                require(kind and kind not in calls, f"Unexpected writer call in {location}")
                calls[kind] = location
    require(len(calls) == 6 and calls["select"] == selector, "Unexpected set of writer calls")

    # The file session's Boolean helper returns the same reactive type as the writer.
    session = selector.split(" ")[1].split(":")[0].rsplit(".", 1)[0]
    helper = rb"L" + re.escape(session.replace(".", "/").encode()) + rb";\.\w+:\(Z\)" + re.escape(writer.split(")")[1].encode())
    sites = list(re.finditer(helper, dump))
    require(len(sites) == 1, "Unexpected number of Boolean helper references")
    target = sites[0].group()
    [(caller, ops)] = methods_containing(dump, target)
    require(ops == ["const/4 v0, #int 1", "invoke-direct {v1, v0}, " + target.decode(),
                    "move-result-object v0", "return-object v0"], "No constant true wrapper")
    return writer, calls, target.decode(), caller


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    parser.add_argument("--dexdump", required=True, type=Path)
    parser.add_argument("--inventory", type=Path, default=Path("evidence/android-archives.json"))
    parser.add_argument("--version", help="Check only one release, including duplicate forms")
    args = parser.parse_args()
    rows = json.loads(args.inventory.read_text(encoding="utf-8"))["archives"]
    cache = {}
    checked = 0
    with tempfile.TemporaryDirectory() as temp:
        dex_path = Path(temp) / "classes3.dex"
        for row in rows:
            if args.version and row["version"] != args.version:
                continue
            path = args.archives / row["file"]
            expected = row["apks"][0]["sha256"]
            if row["format"] == "APK":
                base = path.read_bytes()
            else:
                with ZipFile(path) as bundle:
                    base = bundle.read("com.colgate.hum.apk")
            require(sha256(base).hexdigest() == expected, f"Base mismatch for {row['file']}")
            with ZipFile(io.BytesIO(base)) as archive:
                dex = archive.read("classes3.dex")
            digest = sha256(dex).hexdigest()
            if digest not in cache:
                dex_path.write_bytes(dex)
                proc = subprocess.run([args.dexdump, "-d", dex_path], capture_output=True, check=True)
                # Some releases have malformed debug parameter tables. Report the
                # diagnostics without printing local paths or unrelated app symbols.
                diagnostics = proc.stderr.splitlines()
                require(all(b"invalid stream - problem with parameter iterator" in line
                            for line in diagnostics), "Unrecognized dexdump diagnostic")
                cache[digest] = (*inspect(proc.stdout), len(diagnostics))
                del proc
            writer, calls, helper, caller, warnings = cache[digest]
            print(json.dumps(dict(file=row["file"], dex_sha256=digest, writer=writer, calls=calls,
                                  boolean_helper=helper, true_caller=caller,
                                  parameter_diagnostics=warnings)), flush=True)
            checked += 1
    require(checked, "No matching releases")
    print(json.dumps(dict(verified_bases=checked, distinct_classes3=len(cache))))


if __name__ == "__main__":
    main()
