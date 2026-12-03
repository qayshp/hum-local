# Finding a local iPhone history database

The iPhone release study found a local Realm query for the most recent brushing. In the shipped WebServices framework, `KLBrushing` exposes `durationMs`, `healthKitUUID`, and `kmlJson`. These names identify a plausible local source of brushing time and processed surface data. The Watch extension includes a separate Core Data schema. The exact phone Realm path, whether a backup includes it, and whether a saved row contains surface data still require a real copy of the app's data. [iPhone executable and schema evidence](ios-features.md)

If you already have a completed, unencrypted computer backup of your own iPhone, supply its specific folder. Apple documents where Finder and Apple Devices put backups and how to locate a given backup. [Apple's backup locations](https://support.apple.com/en-us/108809)

```sh
python -m hum_local.ios_backup PATH_TO_ONE_BACKUP
```

The command reads only file rows for the main Colgate Connect app domain, `AppDomain-com.colgate.hum`. It returns the number of indexed files and candidate database paths, lengths, and short file-header signatures. A Realm signature identifies a file format. It supplies no evidence that a particular file contains a brushing table. A file may be absent from the backup, stored under another app domain, or use an unexpected filename. The command reads the completed manifest in immutable SQLite mode. It skips backup settings, Health records, and all other app domains. [Manifest layout](https://github.com/ekuester/List-ManifestDB-From-iOSBackup/blob/master/README.md) · [Realm header validation in source](https://github.com/realm/realm-core/blob/master/src/realm/alloc_slab.cpp)

The inspector passed tests against a synthetic manifest and Realm header. A real backup from the family's iPhone has yet to be checked. The existing account export and separately exported Apple Health time and duration data are usable paths while you evaluate local backup coverage. [Account export](retirement.md) · [Apple Health export](apple-health.md)
