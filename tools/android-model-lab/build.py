"""Build the separate Hum Local diagnostic APK with an installed Android SDK and JDK."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from zipfile import ZipFile


SOURCE = Path(__file__).resolve().parent
ANDROID = "{http://schemas.android.com/apk/res/android}"


def jdk(name):
    if java_home := os.environ.get("JAVA_HOME"):
        return str(Path(java_home) / "bin" / (name + ".exe" if os.name == "nt" else name))
    return name


def compile_dex(android, d8, directory, sources, *, stubs=()):
    classes, dex = directory / "classes", directory / "dex"
    classes.mkdir(parents=True)
    dex.mkdir()
    subprocess.run([jdk("javac"), "-encoding", "UTF-8", "-source", "8", "-target", "8",
                    "-classpath", android, "-d", classes, *sources, *stubs], check=True)
    jar = directory / "classes.jar"
    stub_jar = directory / "stubs.jar"
    # Only the authored callback implementation is executable. The two signature
    # stubs are available to the build tools and stay out of the generated DEX.
    with ZipFile(jar, "w") as compiled, ZipFile(stub_jar, "w") as declarations:
        for item in classes.rglob("*.class"):
            name = item.relative_to(classes).as_posix()
            if stubs and name.startswith("com/kolibree/kml/"):
                declarations.write(item, name)
            else:
                compiled.write(item, name)
    classpath = ["--classpath", stub_jar] if stubs else []
    subprocess.run([d8, "--lib", android, *classpath, "--min-api", "35",
                    "--output", dex, jar], check=True)
    return dex / "classes.dex"


def manifest_for(work, standalone):
    manifest = SOURCE / "AndroidManifest.xml"
    if not standalone:
        return manifest
    tree = ElementTree.parse(manifest)
    root = tree.getroot()
    root.set("package", "org.humlocal.coach")
    root.set(ANDROID + "versionCode", "1")
    root.set(ANDROID + "versionName", "0.1.0-preview.1")
    application = tree.find("application")
    application.set(ANDROID + "debuggable", "false")
    for activity in list(application.findall("activity")):
        if activity.get(ANDROID + "name") == ".ReplayActivity":
            application.remove(activity)
        else:
            activity.set(ANDROID + "name", "org.humlocal.scorelab.CoachActivity")
    ElementTree.register_namespace("android", ANDROID[1:-1])
    result = work / "AndroidManifest.xml"
    tree.write(result, encoding="utf-8", xml_declaration=True)
    return result


def build(sdk, output, signing_key, *, standalone=False):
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
        bridge = SOURCE / "bridge"
        app_dex = compile_dex(android, d8, work / "app", sorted(SOURCE.glob("*.java")))
        callback_dex = compile_dex(android, d8, work / "bridge", [bridge / "LiveCallback.java"],
                                   stubs=sorted((bridge / "stubs").glob("*.java")))

        unsigned, aligned, signed = (work / name for name in ("unsigned.apk", "aligned.apk", "signed.apk"))
        subprocess.run([aapt, "link", "-I", android, "--manifest", manifest_for(work, standalone),
                        "-o", unsigned], check=True)
        with ZipFile(unsigned, "a") as apk:
            apk.write(app_dex, "classes.dex")
            apk.write(callback_dex, "assets/hum-local-live-callback.dex")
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
    parser.add_argument("--standalone", action="store_true",
                        help="build the non-debuggable coaching app with no lab entry activity")
    args = parser.parse_args()
    try:
        signing_key = args.lab_key or args.output.with_name("hum-score-lab.p12")
        build(args.sdk.resolve(), args.output.resolve(), signing_key.resolve(), standalone=args.standalone)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Could not build the Android lab APK. {error}\n")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
