# Working on Hum Local

Hum Local supports account-free brushing, history recovery and local coaching for Bluetooth hum handles. Keep the core usable offline. Connect archives and the original Android model are optional, private research inputs.

1. Read the [project handoff](docs/project-handoff.md) for the tested revision, evidence limits and [open work](docs/project-handoff.md#roadmap). Check the actual branch, diff, issue updates and PRs before editing. Preserve concurrent work. For research branches and local experiments, consult the [inventory](docs/experiment-inventory.md) before importing anything.
2. Use [Contributing](CONTRIBUTING.md) for the source map, dependencies, build and test commands and shared boundaries. Read just the linked guide for your task. For stock app research, start with the [preservation record](docs/preservation-handoff.md).
3. From the root with Python 3.11+, run `python -B -S -m unittest tests/test_android_room.py tests/test_ios_backup.py tests/test_surfaces.py` for an offline baseline. Run relevant [component checks](CONTRIBUTING.md#component-checks) before handing off. Record any checks you could only inspect.

## Invariants

- Preserve originals and provenance. Verify integrity before attaching derived scores. Keep dates, units, source identity and prior attribution intact. Missing measurements, timeouts and unsupported replies are unknown. A recorded zero is data.
- Separate prompt time, motor time, processed measurements and estimates. Local assignments do not change firmware ownership. A Bluetooth identifier can change across computers.
- Use synthetic fixtures by default. Work on copies. Keep personal data, raw logs, identifiers, licensed binaries, credentials, snapshots and signing material out of Git, issues and test output shared with others.
- Leave preserved installations alone. Use a dedicated disposable simulator. Get explicit authorization before hardware experiments or private recovery. A Classic count opens a file session. Legacy counts use a direct read. Selecting a recording may change the queue. Never automate setup, clock changes, reset, erase, firmware operations, installation on personal devices or publication as routine verification.

## Definition of done

In the same change or PR, update the affected guide for changed behavior, decisions and rationale, findings or verification. Record date, source revision or build, environment, input type, outcome and limits. Distinguish observed, reported, simulated and inferred results. Keep conflicting evidence with its scope.

When status or direction changes, update the [handoff](docs/project-handoff.md) and reference the tracking issue. Leave the next useful check, prerequisites and success condition. Distinguish source, packaged, installed and running versions. For scheduled work, record the trigger, update path and last verified outcome. Check affected links, examples and public outputs, including attribution, logs and artifacts. Routine edits need only relevant updates. Use the [periodic review](CONTRIBUTING.md#periodic-review) for broader reconciliation.
