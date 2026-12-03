from contextlib import closing
from hashlib import pbkdf2_hmac, sha1, sha256
import json
from pathlib import Path
import plistlib
import sqlite3
import struct
import tempfile
from tempfile import TemporaryDirectory
from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad
    from iphone_backup_decrypt import EncryptedBackup
except ImportError as exc:
    raise SkipTest("Optional encrypted iPhone backup dependency is unavailable") from exc

from hum_local.ios_backup import DOMAIN, GROUP_DOMAIN
from hum_local.ios_encrypted import copy_encrypted_realm, inspect_encrypted


TEST_PASSWORD = "synthetic-finder-fixture"
APP_PATH = "Library/Application Support/Synthetic Brushings.realm"
WRONG_HEADER_PATH = "Documents/Not a Realm.db"
DECOY_DOMAIN = "AppDomain-com.example.unrelated"
SALT = b"fake-salt-0123456789"
FIRST_SALT = b"fake-dpsl-9876543210"


def synthetic_key(label):
    return sha256(b"hum-local synthetic fixture key " + label).digest()


def wrap(wrapping_key, unwrapped_key):
    return AES.new(wrapping_key, AES.MODE_KW).seal(unwrapped_key)


def encrypt(key, plaintext):
    return AES.new(key, AES.MODE_CBC, iv=bytes(16)).encrypt(pad(plaintext, AES.block_size))


def keybag_item(tag, value):
    if isinstance(value, int):
        value = struct.pack(">I", value)
    return struct.pack(">4sI", tag, len(value)) + value


def synthetic_keybag(class_keys):
    # Fixture-only iteration counts. Both Finder backup KDF stages still run.
    first_rounds, second_rounds = 41, 59
    intermediate = pbkdf2_hmac("sha256", TEST_PASSWORD.encode(), FIRST_SALT, first_rounds, 32)
    passphrase_key = pbkdf2_hmac("sha1", intermediate, SALT, second_rounds, 32)
    items = [
        (b"VERS", 5), (b"TYPE", 1), (b"UUID", bytes(range(16))), (b"WRAP", 1),
        (b"DPSL", FIRST_SALT), (b"DPIC", first_rounds), (b"SALT", SALT), (b"ITER", second_rounds),
    ]
    for protection_class, key in class_keys.items():
        items.extend([
            (b"UUID", bytes([protection_class]) * 16), (b"CLAS", protection_class), (b"WRAP", 2),
            (b"KTYP", 0), (b"WPKY", wrap(passphrase_key, key)),
        ])
    return b"".join(keybag_item(tag, value) for tag, value in items)


def file_metadata(size, protection_class, wrapped_key):
    class_prefix = struct.pack("<I", protection_class)
    contents = [
        "$null",
        {"$class": plistlib.UID(3), "ProtectionClass": protection_class, "Size": size,
         "EncryptionKey": plistlib.UID(2), "Mode": 0o100644},
        {"$class": plistlib.UID(4), "NS.data": class_prefix + wrapped_key},
        {"$classname": "MBFile", "$classes": ["MBFile", "NSObject"]},
        {"$classname": "NSData", "$classes": ["NSData", "NSObject"]},
    ]
    return plistlib.dumps({
        "$version": 100000, "$archiver": "NSKeyedArchiver",
        "$top": {"root": plistlib.UID(1)}, "$objects": contents,
    }, fmt=plistlib.FMT_BINARY)


def make_backup(root, files):
    root.mkdir()
    class_keys = {1: synthetic_key(b"class one"), 4: synthetic_key(b"class four")}
    manifest_key = synthetic_key(b"database key")
    manifest_path = root / "Manifest.db"
    with closing(sqlite3.connect(manifest_path)) as database, database:
        database.execute("CREATE TABLE Files(fileID TEXT PRIMARY KEY, domain TEXT, relativePath TEXT, flags INTEGER, file BLOB)")
        for domain, relative_path, plaintext, protection_class in files:
            item_id = f"{domain}-{relative_path}".encode("utf-8")
            file_id = sha1(item_id).hexdigest()
            key = synthetic_key(item_id)
            metadata = file_metadata(len(plaintext), protection_class, wrap(class_keys[protection_class], key))
            database.execute("INSERT INTO Files VALUES (?, ?, ?, 1, ?)", (file_id, domain, relative_path, metadata))
            path = root / file_id[:2] / file_id
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(encrypt(key, plaintext))
        database.execute("INSERT INTO Files VALUES (?, ?, ?, 2, NULL)",
                         ("a" * 40, GROUP_DOMAIN, "Library/Directory.realm"))
    manifest_path.write_bytes(encrypt(manifest_key, manifest_path.read_bytes()))
    (root / "Manifest.plist").write_bytes(plistlib.dumps({
        "IsEncrypted": True,
        "BackupKeyBag": synthetic_keybag(class_keys),
        "ManifestKey": struct.pack("<I", 4) + wrap(class_keys[4], manifest_key),
    }, fmt=plistlib.FMT_BINARY))


def realm_bytes(marker):
    # The copy step only checks the Realm file header. These contents are invented.
    return bytes(16) + b"T-DB" + bytes([24, 0, 0, 0]) + marker


class EncryptedBackupTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="encrypted backup fixture ")))
        self.backup = self.root / "Synthetic iPhone backup"
        self.destination = self.root / "Saved brushings.realm"
        self.app_realm = realm_bytes(b"app database")
        self.group_realm = realm_bytes(b"group database")
        make_backup(self.backup, [
            (DOMAIN, APP_PATH, self.app_realm, 1),
            (DOMAIN, APP_PATH + ".lock", b"not part of the copy", 1),
            (GROUP_DOMAIN, APP_PATH, self.group_realm, 4),
            (GROUP_DOMAIN, WRONG_HEADER_PATH, b"SQLite format 3\x00" + bytes(20), 4),
            (DECOY_DOMAIN, APP_PATH, realm_bytes(b"out of scope"), 1),
        ])
        self.originals = self.backup_files()

    def backup_files(self):
        return {path.relative_to(self.backup): path.read_bytes()
                for path in self.backup.rglob("*") if path.is_file()}

    def test_discards_the_decrypted_index_and_staged_file_on_failure(self):
        mkdtemp = tempfile.mkdtemp
        created = []

        def record_directory(*args, **kwargs):
            folder = mkdtemp(*args, **kwargs)
            created.append(Path(folder))
            return folder

        with patch("tempfile.mkdtemp", side_effect=record_directory):
            with self.assertRaisesRegex(ValueError, "Realm header"):
                copy_encrypted_realm(self.backup, GROUP_DOMAIN, WRONG_HEADER_PATH,
                                     self.destination, TEST_PASSWORD)
        self.assertEqual(len(created), 2)
        self.assertTrue(all(not folder.exists() for folder in created))
        self.assertFalse(self.destination.exists())

    def test_fixture_round_trips_with_public_reader(self):
        reader = EncryptedBackup(backup_directory=str(self.backup), passphrase=TEST_PASSWORD)
        self.assertTrue(reader.test_decryption())
        self.assertEqual(reader.extract_file_as_bytes(APP_PATH, domain_like=DOMAIN), self.app_realm)
        self.assertEqual(reader.extract_file_as_bytes(APP_PATH, domain_like=GROUP_DOMAIN), self.group_realm)

    def test_inspection_discloses_only_candidate_metadata_from_allowed_domains(self):
        result = inspect_encrypted(self.backup, TEST_PASSWORD)
        self.assertIs(result["encrypted"], True)
        self.assertEqual((result["domain"], result["app_group_domain"]), (DOMAIN, GROUP_DOMAIN))
        self.assertEqual((result["app_file_count"], result["app_group_file_count"]), (2, 2))
        candidates = result["database_candidates"]
        self.assertCountEqual([(candidate["domain"], candidate["app_path"]) for candidate in candidates],
                              [(DOMAIN, APP_PATH), (GROUP_DOMAIN, APP_PATH), (GROUP_DOMAIN, WRONG_HEADER_PATH)])
        self.assertTrue(all(candidate["header_signature"] is None for candidate in candidates))
        text = json.dumps(result)
        self.assertNotIn(TEST_PASSWORD, text)
        self.assertNotIn(DECOY_DOMAIN, text)
        self.assertEqual(self.backup_files(), self.originals)

    def test_copies_exact_selected_realm_and_leaves_source_untouched(self):
        result = copy_encrypted_realm(self.backup, GROUP_DOMAIN, APP_PATH, self.destination, TEST_PASSWORD)
        self.assertEqual((result["domain"], result["app_path"], result["bytes"]),
                         (GROUP_DOMAIN, APP_PATH, len(self.group_realm)))
        self.assertEqual(self.destination.read_bytes(), self.group_realm)
        self.assertEqual(set(self.root.iterdir()), {self.backup, self.destination})
        self.assertEqual(self.backup_files(), self.originals)

    def test_wrong_passphrase_produces_no_copy(self):
        wrong_passphrase = "wrong-synthetic-password"
        with self.assertRaises(ValueError):
            inspect_encrypted(self.backup, wrong_passphrase)
        with self.assertRaises(ValueError):
            copy_encrypted_realm(self.backup, GROUP_DOMAIN, APP_PATH, self.destination, wrong_passphrase)
        self.assertEqual(set(self.root.iterdir()), {self.backup})
        self.assertEqual(self.backup_files(), self.originals)

    def test_rejects_unapproved_path_and_decrypted_non_realm_header(self):
        for domain, app_path in (
            (DECOY_DOMAIN, APP_PATH),
            (GROUP_DOMAIN, APP_PATH.lower()),
            (DOMAIN, APP_PATH + ".lock"),
            (GROUP_DOMAIN, WRONG_HEADER_PATH),
        ):
            with self.subTest(domain=domain, app_path=app_path), self.assertRaises(ValueError):
                copy_encrypted_realm(self.backup, domain, app_path, self.destination, TEST_PASSWORD)
        self.assertEqual(set(self.root.iterdir()), {self.backup})
        self.assertEqual(self.backup_files(), self.originals)

    def test_rejects_domain_case_lookalike_that_would_also_match_upstream_like(self):
        backup = self.root / "Synthetic case collision"
        make_backup(backup, [
            (DOMAIN, APP_PATH, self.app_realm, 1),
            (DOMAIN.lower(), APP_PATH, realm_bytes(b"case-lookalike"), 1),
        ])
        result = inspect_encrypted(backup, TEST_PASSWORD)
        self.assertEqual(result["app_file_count"], 1)
        with self.assertRaisesRegex(ValueError, "match exactly one"):
            copy_encrypted_realm(backup, DOMAIN, APP_PATH, self.destination, TEST_PASSWORD)
        self.assertFalse(self.destination.exists())

    def test_keeps_existing_destination_and_refuses_destination_inside_backup(self):
        self.destination.write_bytes(b"preexisting output")
        with self.assertRaises(FileExistsError):
            copy_encrypted_realm(self.backup, GROUP_DOMAIN, APP_PATH, self.destination, TEST_PASSWORD)
        self.assertEqual(self.destination.read_bytes(), b"preexisting output")
        with self.assertRaises(ValueError):
            copy_encrypted_realm(self.backup, GROUP_DOMAIN, APP_PATH, self.backup / "new.realm", TEST_PASSWORD)
        self.assertEqual(self.backup_files(), self.originals)
