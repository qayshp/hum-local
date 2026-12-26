# When to use two AI models at once

Start with one question. **If you can name two different ways to get evidence, give one to each session.** If you can name only one, try a second session later as a reviewer. Two models agreeing on a guess is still a guess.

In Hum Local we wanted to know whether the original GoPirate game files still existed. One investigation found older apps that shipped the scenes inside the installer. Another found the catalog that named the files for newer apps. We would have missed part of the answer if we had stopped at either success.

**Second case study** · [How three investigations recovered and compared firmware](parallel-ai-firmware.md) follows the handoffs between FreeBuff, FreeMilk and Codex. It includes an exercise for comparing models with the same inputs. The game account below stops at the pull request merge. For subsequent work see the [two archive layouts and release proposal](game-asset-search.md#the-separate-linux-package-and-release-proposal) and [later gameplay tests](android-games.md#one-profile-and-one-virtual-he1).

## What the second investigation contributed

The distinction that mattered was **when the information crossed between sessions**. Here is what we can attribute from the [search history](game-asset-search.md) through the [December 13, 2026 merge](https://github.com/qayshp/hum-local/commit/e300927).

| When | What we learned | What changed |
| --- | --- | --- |
| Before the exchange | The Surface and Mac already had hum Android 2.17.0 and iPhone 2.13.2, knew that the player expected two files, and had seen a catalog reject anonymous requests. The Mac could display the game card, but the app asked for a brush. | We had the player and knew what to look for. We lacked the actual download addresses. |
| While both searches were running | The owner pasted progress from the other investigation about Kolibree 2.6.1, failed requests and difficulties obtaining Android 2.17.0. The owner also suggested investigating the standalone Rabbids app. | Kolibree 2.6.1 itself had only a loader, but it gave us a reason to check earlier releases. Build 6825 identified the 2.17.0 copy we already had. The pasted updates supplied neither a working catalog nor the list of older apps containing the game. |
| Before pull request 9 appeared | The Mac [checked 32 older packages](https://github.com/qayshp/hum-local/commit/eac011a). Nineteen contained six built GoPirate scenes in [five distinct sets](legacy-android-games.md#what-survived). | The earlier tip helped redirect the search. The package inventory and scene checks were new work on the Mac. The standalone Rabbids app remained unresolved. |
| While the Mac tested offline setup | Two attempts with Colgate Connect 1.0.6 stopped at profile setup. Meanwhile, pull request 9 from the Linux investigation supplied the first successful Android and iOS catalog results in this project. It reported that the service accepted `IOS` and rejected `IPHONE`. | Reading the pull request gave us addresses, sizes, hashes and object counts for 12 GoPirate, Rabbids and Archaeology files. The Mac had demonstrated no independent route to those addresses. This was the decisive contribution to recovering the newer games. |
| After the handoff | The Mac fetched all 12 files from the listed addresses without a login or cookies, measured 149,727,442 bytes in total, compared every SHA-256 and parsed the files with a different version of UnityPy. [Pull request 10](https://github.com/qayshp/hum-local/pull/10) preserved the combined findings and restore checks. | The Mac independently verified the **files**. The successful **catalog requests** remain attributed to Linux. Neither investigation demonstrated offline gameplay or a working brush controller. |

Would the Mac eventually have found the addresses alone? We cannot know. We can say which leads changed the search and which evidence first arrived in the other investigation. The computers, tools and available files differed, and the other model's exact identity was unconfirmed. This case cannot rank the models.

There was also a cost to combining work. Pull request 9 included client credentials. We carried the findings into 10 without copying the credentials, merged 10 and closed 9. Closing a pull request does not erase its history. Review what each session plans to publish **before** it pushes.

## A practical way to split the work

1. **Agree on what counts as success.** For preservation, a screenshot of a game card is a lead. A complete file with a recorded source, length and checksum that survives a restore is a result. Playing it is a separate test.
2. **Give both sessions the same starting facts and different assignments.** Include the repository revision, available inputs, what each can touch and a stopping point. Let them make an initial pass before sharing conclusions. This reduces the chance that both inherit the same bad assumption.
3. **Share a short update at a decision point.** Useful times include finding an exact version, hitting a blocker the other computer might solve, or obtaining a file the other session can check. Paste observations and sources. Skip speculation, full transcripts, credentials, private links and personal data.
4. **Give one session responsibility for integration.** Prefer read-only research or separate branches. Only one operator should control a device, account or preserved installation. Before merging, check the latest branch tips, compare each unique finding and retain its source. Follow the [project boundaries](../CONTRIBUTING.md).
5. **Ask for a check that could fail.** Have the verifier calculate hashes from the bytes before comparing them with the report. A SHA-256 is a fingerprint of a file. Matching fingerprints give strong evidence of identical bytes. They say nothing about whether a game will launch. Our [restore check](game-asset-search.md#check-a-restored-or-repacked-bundle-set) also caught a one-byte change that left the file size unchanged.

### Two starter prompts

Open two fresh chats with access to the same repository revision, or attach just the named public evidence file to each. Paste one prompt into each chat. You can use the same AI twice. No game files, Colgate account or emulator are needed.

**Session A, inspect the older installers**

> Read `evidence/legacy-android-games.tsv`. Group the packages by `levels` and `data_sha256`. How does the `gopirate` column compare? Which packages look worth inspecting for embedded scenes? Explain what the table alone cannot prove. Report counts, one example and a way someone else can check your result. Leave the checkout unchanged.

**Session B, inspect the later downloads**

> Read `evidence/game-asset-evidence.json`. Compare the catalog addresses with the recorded downloads by platform and game. Is each project file paired with a scene file? Check for matching filenames across platforms and compare their recorded hashes. Explain what you can verify without the files. Leave the checkout unchanged.

Copy B's report into A and ask which conclusions survive both checks. Compare the answer with the [scene inspection](legacy-android-games.md#what-survived) and [catalog evidence](game-asset-search.md#catalog-evidence).

- The `gopirate` column lists 2.5 for the 13 loader-only packages and is blank for all 19 with built scenes. It records a version from a manifest. Filtering on that label would have discarded every embedded copy.
- Six filenames repeat across platforms. Each Android file has a different hash from its iOS counterpart. Putting them in the same folder risks losing half the collection.

Comparing two lists in the repository checks consistency. To verify the bytes themselves, someone needs authorized access to a private copy.

### A short handoff you can copy

```text
Question and starting revision:
What I observed, with source, platform and version:
What I tried that failed, and the exact scope of that failure:
What I inferred or still cannot establish:
Smallest useful next check and what would count as success:
Who owns edits or device access, and what must remain untouched:
```

For example, an early progress update shared by the owner interpreted 64 rejected requests as proof that the old client was revoked. The evidence supported a narrower statement. Those attempts failed. A later result with a different client configuration succeeded. Even that success left the old client's status unresolved. Recording the conditions prevented us from writing off the whole catalog.

## When to stop

Use one session for a small, well-defined edit or a single stateful operation. Add a reviewer when an error would be costly. Run two searches at once when they can examine different evidence and either could change the next decision. If both need the same missing input, more sessions mostly add coordination work.

Once the files were verified, we stopped repeating the Android setup test. A new test needs a different question or new evidence. The [firmware investigation](firmware.md) illustrates the same rule. A catalog can identify a file that is downloaded separately. A successful game lookup tells us nothing conclusive about which update a specific brush was offered.
