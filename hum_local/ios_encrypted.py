"""Read the two Colgate domains in an encrypted iPhone backup using its existing password."""

from contextlib import ExitStack, contextmanager, redirect_stdout
import getpass
from importlib.metadata import PackageNotFoundError, version
from io import StringIO
import os
from pathlib import Path, PurePosixPath
import plistlib
import shutil
from struct import error as StructError
from tempfile import NamedTemporaryFile, TemporaryDirectory
import warnings

from .ios_backup import DATABASE_SUFFIXES, DOMAIN, FILE_ID, GROUP_DOMAIN, has_realm_header, publish_realm, realm_destination


BACKEND_VERSION = "0.12.0"
DOMAINS = (DOMAIN, GROUP_DOMAIN)


def encrypted_root(path):
    backup = path.resolve(strict=True)
    if Path(os.path.expandvars(str(backup))) != backup:
        raise ValueError("Use a backup path without expandable environment variables.")
    for name in ("Manifest.plist", "Manifest.db"):
        source = backup / name
        if not source.resolve().is_relative_to(backup) or not source.is_file():
            raise ValueError("Supply the completed backup folder with its original manifest files.")
    with (backup / "Manifest.plist").open("rb") as source:
        manifest = plistlib.load(source)
    if not isinstance(manifest, dict) or manifest.get("IsEncrypted") is not True:
        raise ValueError("The selected backup does not declare encryption.")
    wal = backup / "Manifest.db-wal"
    if wal.is_file() and wal.stat().st_size:
        raise ValueError("The manifest has a nonempty WAL. Use an archived, completed backup.")
    return backup


def prompt_password():
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            value = getpass.getpass("Existing iPhone backup password: ")
    except (EOFError, getpass.GetPassWarning) as error:
        raise ValueError("Run the encrypted backup command in a local terminal with hidden password input.") from error
    if not value:
        raise ValueError("An existing backup password is required.")
    return value


def encrypted_backend():
    try:
        installed = version("iphone-backup-decrypt")
        from iphone_backup_decrypt import EncryptedBackup
    except (ImportError, PackageNotFoundError) as error:
        raise ValueError("Install the optional backup support with python -m pip install '.[ios-backup]'.") from error
    if installed != BACKEND_VERSION:
        raise ValueError(f"Install the pinned iphone-backup-decrypt {BACKEND_VERSION} for this workflow.")
    return EncryptedBackup


@contextmanager
def _open_backup(backup, passphrase):
    backend = encrypted_backend()(backup_directory=str(backup), passphrase=passphrase)
    try:
        with backend.manifest_db_cursor() as cursor:
            cursor.execute("PRAGMA trusted_schema = OFF")
            cursor.execute("PRAGMA query_only = ON")
            yield backend, cursor
    finally:
        # The pinned library releases these resources only from its destructor. Close them here,
        # including when a caller keeps a traceback from a failed query or extraction.
        connection = backend._temp_manifest_db_conn
        folder = backend._temporary_folder
        backend._temp_manifest_db_conn = None
        backend._temporary_folder = None
        backend._temp_decrypted_manifest_db_path = None
        try:
            if connection is not None:
                connection.close()
        finally:
            if folder is not None:
                shutil.rmtree(folder)


def _payload(backup, file_id):
    if not isinstance(file_id, str) or not FILE_ID.fullmatch(file_id):
        raise ValueError("Invalid Colgate file identifier in Manifest.db.")
    candidate = backup / file_id[:2] / file_id
    if not candidate.resolve().is_relative_to(backup):
        raise ValueError("A manifest payload points outside the supplied backup.")
    return candidate if candidate.is_file() else None


def _validate_selection(domain, app_path):
    if (domain not in DOMAINS or not isinstance(app_path, str) or
            PurePosixPath(app_path).suffix.lower() not in DATABASE_SUFFIXES):
        raise ValueError("The domain and app path must identify a Colgate database candidate.")


def _exact_file_id(cursor, domain, app_path):
    cursor.execute("SELECT fileID, domain, relativePath FROM Files WHERE relativePath = ? "
                   "AND domain LIKE ? AND flags = 1 LIMIT 2", (app_path, domain))
    matches = cursor.fetchall()
    # The backend's lookup uses LIKE for domain and the manifest's collation for relativePath.
    if len(matches) != 1 or matches[0][1:] != (domain, app_path):
        raise ValueError("The specified domain and app path must match exactly one Colgate database candidate.")
    return matches[0][0]


def inspect_encrypted(backup: Path, passphrase):
    """List exact-domain candidates from a temporary index without decrypting their contents."""
    backup = encrypted_root(backup)
    counts = dict.fromkeys(DOMAINS, 0)
    candidates = []
    with _open_backup(backup, passphrase) as (_, cursor):
        cursor.execute("SELECT domain, fileID, relativePath FROM Files WHERE domain COLLATE BINARY IN (?, ?) "
                       "AND flags = 1 ORDER BY domain, relativePath", DOMAINS)
        for domain, file_id, relative_path in cursor:
            counts[domain] += 1
            if PurePosixPath(relative_path).suffix.lower() not in DATABASE_SUFFIXES:
                continue
            payload = _payload(backup, file_id)
            candidates.append(dict(domain=domain, app_path=relative_path, payload_present=payload is not None,
                                   encrypted_bytes=payload.stat().st_size if payload is not None else None,
                                   header_signature=None))
    return {"encrypted": True, "domain": DOMAIN, "app_file_count": counts[DOMAIN],
            "app_group_domain": GROUP_DOMAIN, "app_group_file_count": counts[GROUP_DOMAIN],
            "database_candidates": candidates}


def copy_encrypted_realm(backup: Path, domain: str, app_path: str, destination: Path, passphrase):
    """Decrypt one exact Colgate Realm candidate and publish the checked bytes once."""
    backup = encrypted_root(backup)
    destination = realm_destination(backup, destination)
    _validate_selection(domain, app_path)

    with _open_backup(backup, passphrase) as (backend, cursor):
        if _payload(backup, _exact_file_id(cursor, domain, app_path)) is None:
            raise FileNotFoundError("The selected Colgate payload is absent from the backup.")
        with TemporaryDirectory(dir=destination.parent, prefix=".hum-realm-") as folder:
            staged = Path(folder) / "colgate.realm"
            backend.extract_file(relative_path=app_path, domain_like=domain, output_filename=str(staged))
            with staged.open("r+b") as output:
                if not has_realm_header(output.read(24)):
                    raise ValueError("The selected database has no readable Realm header.")
                size = os.fstat(output.fileno()).st_size
                os.fsync(output.fileno())
            publish_realm(staged, destination)
    return {"encrypted": True, "domain": domain, "app_path": app_path, "output": str(destination), "bytes": size}


def stage_encrypted_candidates(backup: Path, passphrase, directory: Path,
                               selection: tuple[str, str] | None = None) -> list[dict]:
    """Unlock once and stage only Realm-header candidates in a caller-owned private directory."""
    backup = encrypted_root(backup)
    directory = directory.resolve(strict=True)
    if not directory.is_dir() or directory.is_relative_to(backup):
        raise ValueError("Use an existing private staging directory outside the backup.")
    if selection is not None:
        _validate_selection(*selection)

    results = []
    with ExitStack() as cleanup:
        with _open_backup(backup, passphrase) as (backend, cursor):
            if selection is None:
                cursor.execute("SELECT domain, relativePath FROM Files WHERE domain COLLATE BINARY IN (?, ?) "
                               "AND flags = 1 ORDER BY domain, relativePath", DOMAINS)
                candidates = list(dict.fromkeys((d, p) for d, p in cursor if isinstance(p, str)
                                                and PurePosixPath(p).suffix.lower() in DATABASE_SUFFIXES))
            else:
                candidates = [selection]
            for domain, app_path in candidates:
                result = {"domain": domain, "app_path": app_path, "status": "unreadable"}
                results.append(result)
                try:
                    file_id = _exact_file_id(cursor, domain, app_path)
                except ValueError:
                    if selection is not None:
                        raise
                    continue
                try:
                    payload = _payload(backup, file_id)
                except ValueError:
                    continue
                if payload is None:
                    result["status"] = "missing_payload"
                    continue

                with NamedTemporaryFile(dir=directory, prefix="hum-", suffix=".realm", delete=False) as temporary:
                    staged = Path(temporary.name)
                cleanup.callback(staged.unlink, missing_ok=True)
                try:
                    # The pinned backend can print a diagnostic for size mismatches.
                    with redirect_stdout(StringIO()):
                        backend.extract_file(relative_path=app_path, domain_like=domain, output_filename=str(staged))
                    with staged.open("rb") as stream:
                        if has_realm_header(stream.read(24)):
                            result.update(status="staged", path=staged)
                        else:
                            result["status"] = "not_realm"
                except FileNotFoundError:
                    if not payload.is_file():
                        result["status"] = "missing_payload"
                    else:
                        raise
                except PermissionError as error:
                    if error.filename is None or Path(error.filename) != payload:
                        raise
                except (ValueError, TypeError, KeyError, IndexError, AttributeError, StructError,
                        plistlib.InvalidFileException):
                    # Malformed per-file metadata, a bad wrapped key or invalid ciphertext.
                    pass
                if result["status"] != "staged":
                    staged.unlink(missing_ok=True)
        # On success the caller owns the staged files. On any fatal error this call cleans up its files.
        cleanup.pop_all()
    return results
