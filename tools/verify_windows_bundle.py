"""Compare a local Windows ZIP to a selected Git revision without extracting or running it."""

import argparse
from hashlib import file_digest
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tarfile
from zipfile import BadZipFile, ZipFile


MACHINES = {"arm64": 0xAA64, "amd64": 0x8664}
MODULES = "runtime/Lib/site-packages/hum_local/"
READER = "tools/ios-realm/"
BANNED = {".apk", ".apks", ".xapk", ".ipa", ".aab", ".pem", ".key", ".p12", ".pfx",
          ".mobileprovision", ".realm", ".jsonl", ".brush", ".db", ".sqlite", ".sqlite3",
          ".udid", ".pyc", ".pyo", ".humbackup", ".humkey", ".csv", ".pcap", ".pcapng", ".log"}


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def source_tree(revision):
    """Use only committed files. The current checkout may have unrelated changes."""
    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1"), stderr=subprocess.DEVNULL,
        )

    commit = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    data = git("archive", "--format=tar", commit, "hum_local", "docs/windows-quickstart.md",
               "tools/build_windows_bundle.ps1", "tools/add-windows-iphone-recovery.ps1",
               "tools/windows-dependencies.txt", "tools/windows-iphone-recovery-dependencies.txt",
               "tools/apple_health_brushings.py", "tools/ios-realm")
    with tarfile.open(fileobj=BytesIO(data)) as archive:
        return commit, {entry.name: archive.extractfile(entry).read().replace(b"\r\n", b"\n")
                        for entry in archive if entry.isfile()}


def _expected(tree, recovery):
    files = {MODULES + Path(p).name: data for p, data in tree.items()
             if re.fullmatch(r"hum_local/[^/]+\.py", p)}
    _check(MODULES + "__init__.py" in files, "Missing source package")
    files["Read me.md"] = tree["docs/windows-quickstart.md"]
    files["windows-dependencies.txt"] = tree["tools/windows-dependencies.txt"]
    files["tools/apple_health_brushings.py"] = tree["tools/apple_health_brushings.py"]
    builders = [tree["tools/build_windows_bundle.ps1"]]
    if recovery:
        builders.append(tree["tools/add-windows-iphone-recovery.ps1"])
        files["windows-iphone-recovery-dependencies.txt"] = tree["tools/windows-iphone-recovery-dependencies.txt"]
        for name in ("package.json", "package-lock.json", "read.mjs"):
            files[READER + name] = tree[READER + name]

    # Read literal launcher bodies from the selected builders. Never invoke PowerShell.
    for builder in builders:
        matches = re.findall(rb"@'\n(@echo off\n.*?)\n'@ \| Set-Content [^\n]*\$[bB]undle '([^']+\.cmd)'",
                             builder, re.DOTALL)
        _check(matches, "Unsupported launcher format")
        for body, name in matches:
            files[name.decode("ascii")] = body + b"\n"
    version = re.search(rb"\$runtimeVersion = '([0-9.]+)'", builders[0])
    _check(version, "Unknown Python runtime version")
    return files, version[1].decode("ascii")


def _inventory(package, root):
    seen, files = set(), {}
    _check(sum(i.file_size for i in package.infolist()) <= 512 * 1024**2, "Oversized bundle")
    for entry in package.infolist():
        name = entry.orig_filename.removesuffix("/")
        parts = name.split("/")
        _check(parts[0] == root and "\\" not in name and ":" not in name and "\0" not in name
               and all(part and not part.endswith((" ", ".")) for part in parts)
               and not stat.S_ISLNK(entry.external_attr >> 16), "Unexpected ZIP path")
        _check(name.casefold() not in seen, "Duplicate ZIP path")
        seen.add(name.casefold())
        _check(not {".git", "__pycache__", ".env", "private", "captures"}.intersection(name.casefold().split("/")),
               "Private or generated directory in bundle")
        if entry.is_dir():
            continue
        _, _, path = name.partition("/")
        member = PurePosixPath(path.lower())
        if path != "runtime/Lib/site-packages/pip/_vendor/certifi/cacert.pem":
            _check(member.suffix not in BANNED and member.name not in {"manifest.plist", ".ds_store"}
                   and not member.name.endswith(("-wal", "-shm", "-journal")),
                   "Unexpected private or generated file in bundle")
        files[path] = entry
    return files


def verify(path, architecture, revision, *, recovery=False, allow_unversioned=False):
    commit, tree = source_tree(revision)
    expected, version = _expected(tree, recovery)
    root = f"hum-local-windows-{architecture}" + ("-iphone-recovery" if recovery else "")
    checksum = path.with_name(path.name + ".sha256").read_text(encoding="ascii").strip().split(None, 1)
    with path.open("rb") as stream, ZipFile(stream) as package:
        stream.seek(0)
        digest = file_digest(stream, "sha256").hexdigest()
        _check(checksum == [digest, path.name], "Checksum or ZIP filename mismatch")
        files = _inventory(package, root)
        _check(package.testzip() is None, "ZIP integrity check failed")

        def read(name, limit=8 * 1024**2):
            _check(name in files and 0 < files[name].file_size <= limit, f"Missing or invalid {name}")
            return package.read(files[name])

        versioned = "build-info.json" in files
        if versioned:
            info = json.loads(read("build-info.json", 4096))
            _check(info == dict(source_commit=commit, architecture=architecture, python_version=version,
                                iphone_recovery=recovery) and info["iphone_recovery"] is recovery,
                   "Build metadata mismatch")
        else:
            _check(allow_unversioned, "Missing build-info.json")
        for name, data in expected.items():
            _check(read(name).replace(b"\r\n", b"\n") == data, f"Source mismatch in {name}")
        notices = ["runtime/LICENSE.txt"]
        machines = {"runtime/python.exe": MACHINES[architecture]}
        if recovery:
            notices += [READER + name for name in ("NODE-LICENSE", "node_modules/realm/LICENSE",
                                                  "node_modules/@realm/fetch/LICENSE")]
            # ARM64 also uses x64 Node for Realm.
            for exe in ("node.exe", "node_modules/realm/prebuilds/node/realm.node"):
                machines[READER + exe] = MACHINES["amd64"]
        for name in notices:
            read(name)
        for name, machine in machines.items():
            _check(name in files, f"Missing {name}")
            with package.open(files[name]) as exe:
                header = exe.read(4096)
            offset = int.from_bytes(header[60:64], "little")
            _check(header.startswith(b"MZ") and offset >= 64
                   and header[offset:offset + 6] == b"PE\0\0" + machine.to_bytes(2, "little"),
                   f"Unexpected architecture for {name}")
        for name in files.keys() - expected.keys() - machines.keys() - set(notices) - {"build-info.json"}:
            _check((name.startswith("runtime/") and not name.lower().startswith(MODULES.lower()))
                   or (recovery and name.startswith(READER + "node_modules/")), "Unexpected bundle or package member")
    return dict(source_commit=commit, build_info_present=versioned, architecture=architecture,
                iphone_recovery=recovery, modules=sum(p.startswith(MODULES) for p in expected), sha256=digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="ZIP beside its matching .zip.sha256")
    parser.add_argument("--revision", required=True, help="Trusted local Git tag or commit")
    parser.add_argument("--architecture", choices=MACHINES, required=True)
    parser.add_argument("--iphone-recovery", action="store_true")
    parser.add_argument("--allow-unversioned", action="store_true", help="Permit builds without build-info.json")
    args = parser.parse_args()
    try:
        result = verify(args.bundle, args.architecture, args.revision, recovery=args.iphone_recovery,
                        allow_unversioned=args.allow_unversioned)
    except subprocess.CalledProcessError:
        parser.error("Check the local Git revision and availability of both Windows build scripts")
    except (BadZipFile, OSError, KeyError, RuntimeError):
        parser.error("Check the local Git installation, bundle and matching checksum")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
