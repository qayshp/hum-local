"""Build the separate Hum Local diagnostic APK with an installed Android SDK and JDK."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile


SOURCE = Path(__file__).resolve().parent


def jdk(name):
    if java_home := os.environ.get("JAVA_HOME"):
        return str(Path(java_home) / "bin" / (name + ".exe" if os.name == "nt" else name))
    return name


def build(sdk, output, signing_key):
    android = sdk / "platforms" / "android-35" / "android.jar"
    tools = sdk / "build-tools" / "36.0.0"
    aapt = tools / ("aapt2.exe" if os.name == "nt" else "aapt2")
    d8 = tools / ("d8.bat" if os.name == "nt" else "d8")
    align = tools / ("zipalign.exe" if os.name == "nt" else "zipalign")
    signer = tools / ("apksigner.bat" if os.name == "nt" else "apksigner")
    for component in (android, aapt, d8, align, signer):
        if not component.is_file():
            raise ValueError(f"Missing Android SDK component {component}")
    if output.exists():
        raise FileExistsError(f"Choose a new APK path. {output} already exists.")
    if signing_key == output:
        raise ValueError("Choose separate paths for the APK and lab signing key.")

    with TemporaryDirectory(prefix="hum-score-build-") as temp:
        work = Path(temp)
        classes, dex = work / "classes", work / "dex"
        classes.mkdir()
        dex.mkdir()
        subprocess.run([jdk("javac"), "-encoding", "UTF-8", "-source", "8", "-target", "8",
                        "-classpath", android, "-d", classes, SOURCE / "ReplayActivity.java"], check=True)
        jar = work / "lab.jar"
        with ZipFile(jar, "w") as compiled:
            for item in classes.rglob("*.class"):
                compiled.write(item, item.relative_to(classes).as_posix())
        subprocess.run([d8, "--lib", android, "--min-api", "35", "--output", dex, jar], check=True)

        unsigned, aligned, signed = (work / name for name in ("unsigned.apk", "aligned.apk", "signed.apk"))
        subprocess.run([aapt, "link", "-I", android, "--manifest", SOURCE / "AndroidManifest.xml",
                        "-o", unsigned], check=True)
        with ZipFile(unsigned, "a") as apk:
            apk.write(dex / "classes.dex", "classes.dex")
        subprocess.run([align, "-f", "4", unsigned, aligned], check=True)
        if not signing_key.exists():
            subprocess.run([jdk("keytool"), "-genkeypair", "-storetype", "PKCS12", "-keystore", signing_key,
                            "-storepass", "android", "-alias", "hum-local-lab", "-keyalg", "RSA",
                            "-keysize", "2048", "-validity", "3650", "-dname", "CN=Hum Local Lab"], check=True)
        subprocess.run([signer, "sign", "--ks", signing_key, "--ks-pass", "pass:android",
                        "--out", signed, aligned], check=True)
        subprocess.run([signer, "verify", signed], check=True)
        with signed.open("rb") as source, output.open("xb") as destination:
            shutil.copyfileobj(source, destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path, help="SDK with Android API 35 and Build Tools 36.0.0")
    parser.add_argument("output", type=Path, help="new destination for the lab APK")
    parser.add_argument("--lab-key", type=Path, help="lab signing key (default is hum-score-lab.p12 beside the APK)")
    args = parser.parse_args()
    try:
        signing_key = args.lab_key or args.output.with_name("hum-score-lab.p12")
        build(args.sdk.resolve(), args.output.resolve(), signing_key.resolve())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Could not build the Android lab APK. {error}\n")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
