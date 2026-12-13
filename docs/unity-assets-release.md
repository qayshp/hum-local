# Unity asset release steps

**Prepared December 13, 2026. Nothing is published.** These are the exact steps for the preservation copy that [the recovery record](unity-asset-recovery.md#asset-preservation) recommends: a GitHub Release as the primary copy and an Internet Archive item as the second copy.

The package is built and checked. The two decisions in the next section are yours. Do not run step 1 or step 2 before you answer them.

## Package

| Item | Value |
| --- | --- |
| ZIP | `dist/colgate-unity-assets-2026-12-13.zip` |
| ZIP bytes | 149,778,474 |
| ZIP SHA-256 | `62ebc6930c7957e970eaca2413aa39aeebe65ac80113a7da24f1b955d762909f` |
| Unpacked files | 15 (12 bundles, `README.md`, `manifest.json`, `SHA256SUMS`) |
| Bundle bytes | 149,727,442 |
| Checksum file | `dist/colgate-unity-assets-2026-12-13/SHA256SUMS`, 14 lines |
| Release notes | `docs/unity-assets-release-notes.md` |
| Build command | `python3 -B -S tools/build_unity_asset_release.py` |
| Release tag | `unity-assets-2026-12-13` |
| Archive identifier | `colgate-connect-unity-assets-2026-12-13` |

`tools/build_unity_asset_release.py` reads `evidence/unity-asset-bundles.json` and `private/colgate-unity-assets/`. It stops on the first wrong size, SHA-256 or `UnityFS` header. It writes fixed timestamps and a sorted file order, so a rebuild gives the same ZIP.

The script and the [release notes](unity-assets-release-notes.md) are tracked, so a clone can rebuild the package. The bundles and the ZIP are not tracked: `private/` and `dist/` are in `.gitignore`.

## Build from a clone

A clone has no bundles. Download the 12 recorded URLs into the paths the script expects:

```sh
python3 - <<'PY'
import json, pathlib, urllib.request

root = pathlib.Path("private/colgate-unity-assets")
evidence = json.load(open("evidence/unity-asset-bundles.json"))
for platform in ("ANDROID", "IOS"):
    for bundle in evidence["bundles"][platform]:
        target = root / platform.lower() / f"{bundle['game']}_{bundle['bundle']}"
        target.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(bundle["url"], target)
        print(target, target.stat().st_size)
PY
```

Then build:

```sh
python3 -B -S tools/build_unity_asset_release.py
```

It prints the ZIP size and SHA-256, and stops on a bad download. The 12 CDN URLs were live on 2026-12-13. If they are gone, use the published ZIP as the copy.

## Decide before you publish

1. **Redistribution rights.** These are Colgate's assets, and no license is recorded. A public release and an archive.org item are redistribution. Decide if that is acceptable for a retired app.
2. **The catalog credential.** `manifest.json` is the evidence file, so it holds the app-level client ID and secret. The owner chose no redaction in the repository. The release publishes them in a second public place.

If either answer is no, stop here. The local ZIP and `private/colgate-unity-assets/` still preserve the files.

Also check that `gh auth status` names an account that can write to `qayshp/hum-local`, and that you have about 300 MB of upload bandwidth: one copy to GitHub, one to archive.org.

## Step 0: verify again

```sh
cd /path/to/hum-local
sha256sum dist/colgate-unity-assets-2026-12-13.zip
```

The hash must be `62ebc6930c7957e970eaca2413aa39aeebe65ac80113a7da24f1b955d762909f`.

```sh
rm -rf /tmp/rel-check && mkdir /tmp/rel-check
cd /tmp/rel-check
unzip -q /path/to/hum-local/dist/colgate-unity-assets-2026-12-13.zip
cd colgate-unity-assets-2026-12-13
sha256sum -c SHA256SUMS
```

All 14 lines must print `OK`. Then check the header of each bundle. A correct file prints nothing:

```sh
for f in android/* ios/*; do
  [ "$(head -c 7 "$f")" = UnityFS ] || echo "bad header: $f"
done
```

## Step 1: GitHub Release (primary copy)

### Command line

```sh
cd /path/to/hum-local
gh auth status
gh release create unity-assets-2026-12-13 \
  dist/colgate-unity-assets-2026-12-13.zip \
  dist/colgate-unity-assets-2026-12-13/SHA256SUMS \
  --repo qayshp/hum-local \
  --title "Colgate Connect Unity assets (2026-12-13)" \
  --notes-file docs/unity-assets-release-notes.md
```

The command makes the tag from the default branch, opens a draft release, uploads both assets and then publishes the release. Add `--draft` to stop before it is public. Publish the draft from the web page when you are ready.

The tag points at `main` as it is when you run the command. Merge PR #9 first if the tag should contain the recovery record.

`gh release create` cannot replace an asset. To change the ZIP after upload, delete the release and run the command again.

### Web page

1. Open <https://github.com/qayshp/hum-local/releases/new>.
2. Set the tag to `unity-assets-2026-12-13` and the target to `main`.
3. Set the title to `Colgate Connect Unity assets (2026-12-13)`.
4. Paste `docs/unity-assets-release-notes.md` into the description.
5. Attach `dist/colgate-unity-assets-2026-12-13.zip` and `dist/colgate-unity-assets-2026-12-13/SHA256SUMS`.
6. Press **Publish release**.

### Confirm

```sh
gh release view unity-assets-2026-12-13 --repo qayshp/hum-local
rm -rf /tmp/gh-check
gh release download unity-assets-2026-12-13 --repo qayshp/hum-local --dir /tmp/gh-check
sha256sum /tmp/gh-check/colgate-unity-assets-2026-12-13.zip
```

The downloaded ZIP must give the same hash as step 0. The release page must list both assets.

## Step 2: Internet Archive (second copy)

Every archive.org item must belong to a collection. The community software collection is `open_source_software`, which states an open-source license. These files are not open source, so do not use it.

Use the `test_collection` sandbox for the rehearsal. It removes items after about 30 days, so the rehearsal is not the second copy. For the permanent item, ask archive.org for a collection that accepts the content: `info@archive.org`. Do that before step 2c.

### 2a. Install and sign in

```sh
python3 -m venv ~/.venvs/ia
~/.venvs/ia/bin/pip install internetarchive
~/.venvs/ia/bin/ia --version
~/.venvs/ia/bin/ia configure
```

`ia configure` asks for the archive.org email and password. It writes them to `~/.config/internetarchive/ia.ini`. Keep that file out of the repository. The commands below were checked against `ia` 5.13.0.

### 2b. Rehearse in the sandbox

```sh
cd /path/to/hum-local
ia upload colgate-connect-unity-assets-2026-12-13-test \
  dist/colgate-unity-assets-2026-12-13.zip \
  dist/colgate-unity-assets-2026-12-13/SHA256SUMS \
  --metadata="collection:test_collection" \
  --metadata="mediatype:software" \
  --metadata="title:Colgate Connect Unity assets (2026-12-13) test" \
  --metadata="creator:Colgate-Palmolive Company" \
  --metadata="date:2026-12-13" \
  --metadata="subject:Colgate Connect;Unity;AssetBundle;game preservation" \
  --metadata="description:Rehearsal upload of twelve recovered Unity bundles for Colgate Connect, loader 3.0.3. Not a permanent copy." \
  --checksum --retries=10 --sleep=10
```

Then download the copy and compare the hash:

```sh
rm -rf /tmp/ia-check && mkdir /tmp/ia-check
curl -fL -o /tmp/ia-check/colgate-unity-assets-2026-12-13.zip \
  https://archive.org/download/colgate-connect-unity-assets-2026-12-13-test/colgate-unity-assets-2026-12-13.zip
sha256sum /tmp/ia-check/colgate-unity-assets-2026-12-13.zip
```

The hash must match step 0. Use this rehearsal to see how archive.org shows the item, the files and the metadata.

### 2c. Permanent item

Check that the identifier is free. The command must report that the item does not exist:

```sh
ia metadata colgate-connect-unity-assets-2026-12-13
```

Upload with the collection that archive.org gives you. Replace `YOUR-COLLECTION` with its identifier:

```sh
cd /path/to/hum-local
ia upload colgate-connect-unity-assets-2026-12-13 \
  dist/colgate-unity-assets-2026-12-13.zip \
  dist/colgate-unity-assets-2026-12-13/SHA256SUMS \
  --metadata="collection:YOUR-COLLECTION" \
  --metadata="mediatype:software" \
  --metadata="title:Colgate Connect Unity assets (2026-12-13)" \
  --metadata="creator:Colgate-Palmolive Company" \
  --metadata="date:2026-12-13" \
  --metadata="subject:Colgate Connect;Unity;AssetBundle;game preservation" \
  --metadata="source:https://github.com/qayshp/hum-local/blob/main/docs/unity-asset-recovery.md" \
  --metadata="description:Twelve Unity AssetBundles for the three games in Colgate Connect, loader 3.0.3: GoPirate 2.5, Rabbids 2.7 and Archaeology 2.3, six for Android and six for iOS. Recovered from the production catalog on 2026-12-13 and checked with SHA256SUMS. Colgate's copyrighted content, preserved for research; no license is granted. No game was launched." \
  --checksum --retries=10 --sleep=10
```

`mediatype` cannot be changed after the upload. Do not set `licenseurl`: this package grants no license.

### 2d. Confirm

```sh
ia metadata colgate-connect-unity-assets-2026-12-13
curl -fL -o /tmp/ia-final.zip \
  https://archive.org/download/colgate-connect-unity-assets-2026-12-13/colgate-unity-assets-2026-12-13.zip
sha256sum /tmp/ia-final.zip
```

The item must show the ZIP, `SHA256SUMS`, the collection and the description. The download hash must match step 0.

## Step 3: record the result

After both copies exist, add the release URL (`https://github.com/qayshp/hum-local/releases/tag/unity-assets-2026-12-13`) and the item URL (`https://archive.org/details/colgate-connect-unity-assets-2026-12-13`) to the [preservation section](unity-asset-recovery.md#asset-preservation). Add the ZIP size and hash there. These steps can then say "published".

## Rollback

| Copy | Action | Note |
| --- | --- | --- |
| GitHub Release | `gh release delete unity-assets-2026-12-13 --repo qayshp/hum-local --yes` | Removes the release and its assets. Delete the tag with `git push origin --delete unity-assets-2026-12-13`. |
| archive.org item | The uploader can replace files, but deletion needs archive.org staff. | This is why step 2b comes first. |

## Limits

- The commands were checked against the `ia` 5.13.0 help output and the `gh` manual, but they were not run. Publishing needs your accounts and your approval.
- No game was launched from these bundles. The release records bytes, hashes and parser output only.
- The archive.org collection is a rights decision, not a technical one. The upload fails or is removed if the collection does not accept the content.
