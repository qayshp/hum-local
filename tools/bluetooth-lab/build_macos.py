"""Build the optional Apple Silicon peripheral fixture. Never launch or request Bluetooth."""

import argparse
from hashlib import sha256
from pathlib import Path
import plistlib
import subprocess
import sys


HERE = Path(__file__).resolve().parent
DIGEST = "41e2cbe0d3c8274eb7e5f98cc633bc6c74132f7559e93a886168e38ef7db47a4"


def build(destination):
    frame = bytes.fromhex((HERE / "classic-s4f2.hex").read_text(encoding="ascii"))
    if len(frame) != 604 or sha256(frame).hexdigest() != DIGEST:
        raise ValueError("Unexpected lab recording")
    destination.mkdir(mode=0o700)
    app = destination / "Hum Lab S4F2.app"
    contents = app / "Contents"
    binary = contents / "MacOS" / "HumLab"
    binary.parent.mkdir(parents=True)
    resources = contents / "Resources"
    resources.mkdir()
    (resources / "classic-s4f2.brush").write_bytes(frame)
    info = dict(CFBundleName="Hum Lab S4F2", CFBundleIdentifier="org.humlocal.lab.s4f2",
                CFBundleExecutable="HumLab", CFBundlePackageType="APPL",
                CFBundleVersion="1", CFBundleShortVersionString="1.0",
                LSUIElement=True, LSMinimumSystemVersion="13.0",
                NSBluetoothAlwaysUsageDescription="Advertise the HMS4F2 synthetic test peripheral.")
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    subprocess.run(["xcrun", "swiftc", "-swift-version", "6", "-strict-concurrency=complete",
                    "-warnings-as-errors", "-parse-as-library", "-target", "arm64-apple-macos13.0",
                    HERE / "HumLab.swift", "-o", binary], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", app], check=True)
    subprocess.run(["codesign", "--verify", "--strict", app], check=True)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory outside the checkout")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("Use a Mac with the Swift 6 command line tools.")
    print(build(args.destination.resolve()))
