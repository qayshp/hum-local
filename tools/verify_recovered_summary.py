"""Run the recovered report UI experiment in a new disposable iPhone simulator."""

from hashlib import sha256
import json
from pathlib import Path
from subprocess import check_output, run
from tempfile import TemporaryDirectory
from uuid import UUID


def seed(container):
    # Six fictional rows exercise conflicting date sources, measured zero and missing data.
    records = []
    for index, (person, day, time) in enumerate([
        ("Birch", "2026-01-15", 0), ("Cedar", None, None),
        ("Aspen", "2026-01-03", 1500), ("Maple", "2026-02-01", None),
        ("Aspen", "2026-01-01", None), (None, "2026-01-07", 2500),
    ], 1):
        surfaces = [] if time is None else [{"zone": "UpMolLeExt", "effective_ms": time}]
        records.append(dict(realm_row=index, source_line=index, person=person,
                            assigned_date=day, coverage_status="decoded" if surfaces else "absent",
                            surfaces=surfaces))
    records[0]["created_by_user_at"] = "2026-01-14T23:30:00-08:00"
    records[3]["end_date"] = records[3].pop("assigned_date")
    source = "".join(json.dumps(row) + "\n" for row in records).encode()
    digest = sha256(source).hexdigest()
    report = dict(format="hum-local-colgate-recovered-history", version=1,
                  source_file="Synthetic summary.jsonl", source_sha256=digest, records=records)
    directory = container / "Library/Application Support/recovered-colgate-history"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / (digest + ".json")).open("x", encoding="utf-8") as output:
        json.dump(report, output)


def main():
    sim = ["xcrun", "simctl"]
    project = Path(__file__).resolve().parents[1] / "ios/HumCoach.xcodeproj"
    with TemporaryDirectory(prefix="hum-summary-") as tmp:
        # Accept no existing device ID or user-supplied data path.
        device = str(UUID(check_output([*sim, "create", "Hum summary trial",
                                        "com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro"],
                                       text=True).strip())).upper()
        try:
            run([*sim, "bootstatus", device, "-b"], check=True)
            options = ["-project", project, "-scheme", "HumCoach", "-derivedDataPath", tmp,
                       "-destination", f"platform=iOS Simulator,id={device}",
                       "-parallel-testing-enabled", "NO", "CODE_SIGNING_ALLOWED=NO",
                       "SWIFT_ACTIVE_COMPILATION_CONDITIONS=$(inherited) HUM_SUMMARY_FIXTURE"]
            run(["xcodebuild", "build-for-testing", *options], check=True)
            app = Path(tmp) / "Build/Products/Debug-iphonesimulator/HumCoach.app"
            run([*sim, "install", device, app], check=True)
            container = check_output([*sim, "get_app_container", device,
                                      "com.qayshp.humlocal.coach", "data"], text=True)
            seed(Path(container.strip()))
            result = Path(tmp) / "Summary.xcresult"
            run(["xcodebuild", "test-without-building", *options, "-resultBundlePath", result,
                 "-only-testing:HumCoachUITests/RecoveredSummaryTests"], check=True)
            summary = json.loads(check_output(["xcrun", "xcresulttool", "get", "test-results",
                                               "summary", "--path", result]))
            if summary["passedTests"] != 1 or summary["totalTestCount"] != 1:
                raise SystemExit("Expected exactly one passing summary test")
            print("Verified the synthetic summary test")
        finally:
            run([*sim, "shutdown", device], check=False)
            run([*sim, "delete", device], check=True)


if __name__ == "__main__":
    main()
