# ECHO · JWST Supernova Archive

ECHO displays archival JWST images, colour previews and extracted spectra at supernova positions. The GitHub Pages edition keeps the same image and spectrum tools while serving encrypted static files. Its team login unlocks those files locally in the browser; the password is never sent to GitHub.

## Build

Use Node 22.13 or newer and Python 3.11 or newer:

```
npm ci
npm run build:github
python -m venv .venv
.venv/bin/pip install -r pipeline/requirements.txt
.venv/bin/python pipeline/export_github.py
```

The frontend is built from `static/`, using the existing `app/` components. `vite.github.config.ts` uses `/echo-jwst/` by default; set `ECHO_PAGES_BASE` when using a different repository path. Images and spectra have separate `index.html` entry points, so direct SN links work without server routing.

Export requires a complete local archive cache and a private team access configuration. This installation reuses the existing HISS `[access]` username and password in its private local configuration. Credentials are not part of this repository. A fresh installation must provision its own access file and update the local configuration paths before running the updater.

`pipeline/hydrate_github.py` is the one-time migration helper for the legacy Sites-hosted archive; it imports missing assets with existing local Keychain authorization. Routine GitHub updates do not use Sites or its credentials.

## Data and access

`docs/` contains the deployed static website and encrypted catalogues. Encrypted image, FITS and spectral assets live in `archive-data/` at the repository root, outside the Pages bundle. The browser retrieves these content-addressed files from GitHub raw using the same team key; GitHub permits cross-origin reads. Existing files are retained for open sessions, and new assets and catalogue references are committed together. Catalogues, SN associations, rendered stamps, calibrated FITS cutouts and spectrum JSON are gzip-compressed and encrypted with AES-256-GCM. Rendered previews use lossless WebP when it is smaller than PNG; the export verifies every RGBA pixel and embedded colour profile against the original PNG. The resource manifest supplies the actual image MIME type, while logical preview paths retain their existing `.png` aliases. High-bit-depth or specially colour-tagged PNGs stay in their original format. FITS files use reversible four-byte-plane shuffling before gzip to improve compression; the browser reverses this after decryption. This preserves every original FITS byte, including pixel values, headers and checksums. Legacy unshuffled files remain readable. A PBKDF2-SHA256 key is derived from the team username and password with 600,000 iterations. Each encrypted payload is bound to its resource path, and unchanged payloads keep stable content-addressed filenames. Decrypted images use temporary browser blob URLs; FITS downloads reproduce the original bytes.

GitHub serves the encrypted files publicly. This is client-side encryption, not server-side account access: it has no server login throttling, per-person permissions or remote session revocation. The derived key is kept only in the browser tab's session storage for up to 12 hours; sign-out clears it. Previously downloaded data cannot be revoked, and an old password can still unlock old encrypted Git history. Choose a strong, unique team password and use a fresh encryption generation when changing access policy. API keys, publishing tokens and the team password must never be committed.

Public output is validated with an explicit file allowlist. Every exported resource is decrypted before publication: lossless image previews are checked pixel-for-pixel and all other resources are checked byte-for-byte. Builds fail if any ready asset is missing or the site exceeds a 970 MB size budget, retaining 30 MB below the Pages limit. Source data remain in the local cache; an unsuccessful build never replaces the live Pages deployment. The 970 MB budget applies to the Pages bundle; archive bytes are reported separately. Large continued growth will require dedicated object storage rather than indefinitely expanding Git history.

## Local updates

```
.venv/bin/python pipeline/run_github_mac.py --check
/usr/bin/caffeinate -i .venv/bin/python pipeline/run_github_mac.py --publish
```

The updater downloads the daily TNS catalogue using locally stored bot access, checks public and restricted MAST metadata, generates/reuses image cutouts and colour previews, updates the all-redshift spectral catalogue, and refreshes HISS cross-links. Restricted images remain metadata-only until MAST confirms public access. It then encrypts the completed archive and publishes the generated site to `main:/docs`. Publication requires a local GitHub credential with access to the repository and Pages configuration; it is never uploaded to the site.

The Mac schedule is installed separately after a verified publication and confirmation that the obsolete cloud task is paused. The daily scan is due at 06:00 Hawaii time. The Mac checks hourly and at login, retrying a failed or missed scan while the Mac is awake. A completed daily publication is skipped on subsequent checks. A verified spectral fallback counts as that day’s completed attempt while retaining its original spectral timestamp and warning; it is attempted again the next day. The website remains available when the Mac is asleep or off; new data wait for its next successful run. Inspect `local/github-status.json`, `local/github-publication.json` and `local/logs/` for local operation status. These files are ignored by Git.

The images and spectra pages show their own last successful scan time in Hawaii time, with an overdue notice after 36 hours. A spectral archive request failure can retain a complete, previously verified spectral catalogue while publishing a successful imaging scan. The old spectral timestamp stays unchanged and a visible notice identifies the failed refresh. An incomplete or missing spectral cache still stops publication.

Builds and the owned publication checkout live outside Documents, under
`~/Library/Caches/edu.hawaii.echo` on macOS (`$XDG_CACHE_HOME/echo` or
`~/.cache/echo` elsewhere). `ECHO_GITHUB_WORK_DIR` overrides that location; choose
an unsynced directory. Each scheduled run builds into a fresh temporary folder
there and removes only that run's generated output afterwards. Manual builds and
exports use `github-site` under the same root. Archive inputs and scientific
results remain in `local/cache`.

An interrupted publication with uncommitted files is preserved as a
`github-publication-recovery-*` directory before fetching a clean checkout.
Unexpected remotes are rejected, and pushes remain fast-forward only. Old
`local/github-site` and `local/github-publication` directories are no longer used
or cleared by the updater. Status records identify the failed phase. To retry
publication of a completed, validated scan without downloading it again, run:

```
.venv/bin/python pipeline/run_github_mac.py --publish --export-only
```

The HISS reciprocal links should use the public ECHO origin `https://cashall-supernova.github.io/echo-jwst/`. Individual destinations are `#SN2023ixf` for imaging and `spectra/#SN2023ixf` for spectra. HISS includes its matched links in its encrypted index on subsequent builds.

## Scientific scope

JWST images and Latest images default to **Recent activity**: the most recent
recorded SN addition, public-image match, or public release. A newly catalogued
SN with older pre-explosion images therefore appears near the top. Rows explain
the event, and separate public-release and observation-date sorts remain
available. Arrival dates persist across daily rescans and coordinate recentering;
unknown historical arrival dates remain unknown. Rebuilding or republishing the
website does not count as new activity.

Both catalogues search every classified TNS SN with valid coordinates before applying a distance selection. Images and spectra open with the nearby filter (reported z < 0.02, or separately sourced host/historical evidence when the SN redshift is absent). All redshifts and Unknown distance expose the wider sample. Historical OSC and SIMBAD records are also indexed at all redshifts, including unknown values; the distance cut is applied only in the interface. Distinct current TNS designations are preserved when historical aliases conflict. SIMBAD responses must match an independent full-catalogue count. Unclassified transients and incomplete historical catalogues still limit completeness. Archive footprint coverage is not a confirmed SN detection.

The daily update also checks TNS individual-record metadata for classified SNe with no bulk redshift. Lookups are cached for seven days, refreshed sooner after a TNS record changes, and retried on the next run after failure. Reported host associations are coordinate-checked; proximity alone never assigns a host. Reviewed host distances live in `data/host-distances.json` with literature references. These and historical redshifts remain separate from the original null TNS value. Archive updates contains a downloadable audit of every missing-redshift record, its evidence, footprint matches and usable stamps. Unresolved entries remain indexed and searchable.

`pipeline/update.py --rematch --tns-catalog local/cache/tns-public.zip` re-runs matching and cutout generation against complete cached archive indexes; both TNS and MAST inputs must be less than 48 hours old. Use `ECHO_WORK_DIR=local/cache` and hold the same `local/run.lock` as the scheduled updater when doing manual cache work.

Colour previews currently require three usable filters from the same UTC day, instrument and program; MIRI and NIRCam remain separate. Multi-day mosaics are deliberately excluded. Display contrast, spectral binning, smoothing, epoch offsets and line markers change the visualisation, not the original downloaded measurements. No forced photometry or independent star-based registration is performed.

## Reviewed SN positions

The updater can apply individually reviewed optical positions from the ignored
`local/position-refinements.json` file (`version: 1`, `objects` keyed by canonical
SN name). A record contains reviewed RA/Dec, the original catalogue source and
coordinates, a review date, method, uncertainty note and reference URLs. These
measurements are included in the encrypted catalogue, never the public source.
The `pipeline/positions.py` module validates them before footprint matching.
A change to the source catalogue position beyond 0.001 arcsec suspends the
refinement for review; no JWST peak is automatically selected as an SN.

Refined cutouts retain the archive WCS and record adopted coordinates in SNRA /
SNDEC, the original position in CATRA / CATDEC, and provenance in SNPSRC /
CATPSRC / POSSHIFT. The image page documents the adopted position and links its
optical evidence. Recentring does not reset an image's first-seen date. Keep the
private refinement file when moving the updater to another machine.

If SIMBAD is unavailable, the updater retains the last valid historical supplement and its original retrieval date. A visible catalogue notice identifies this fallback. Fresh, validated TNS data and complete MAST queries remain required; an unavailable or invalid historical cache stops publication. SIMBAD is retried on every full update.

All level-2 and level-3 image metadata requests, both public and restricted, use a complete MAST observation-ID index followed by bounded ID-range batches. Every batch must return exactly the expected IDs, and the combined result must pass the row-count and uniqueness checks. This avoids both large-request timeouts and unstable offset pagination.

Spectral metadata uses the same bounded-request approach, preserving legitimate spectrum/cube rows for a shared observation ID. Timed-out batches are split into smaller requests; the complete response must match the initial advertised row count before it can replace the spectral index.

Historical backfills process up to 300 cutouts per daily update, prioritizing TNS fields and sharing the remaining budget across historical fields. All footprint matches are published immediately with queued stamps labelled explicitly. Completed stamps remain available while older calibration checks wait behind new products. Failed recalibration checks retain the last validated cutout. Use `--limit 0` for an unbounded manual backfill, or `--priority-sn SN1999gu` to finish a requested field first. Queues resume from the persisted snapshot and stamp cache; no distance selection is applied to the queue.

Spectral product lists use at most ten observation IDs per request and three workers. Each response is allowed up to 240 seconds, bounded by the remaining five-minute budget per group; large related-product lists can legitimately take over two minutes. Timed-out requests split within that budget. Network failures are deferred until the other groups finish, then retried one observation at a time, each with its own five-minute budget and the same overall worker limit. Successful groups are retained during that retry. A failed retry or incomplete response still retains the prior verified spectral catalogue; partial product lists cannot replace it. Image and spectral batch results must pass the completeness checks before publication.

Verified product groups are checkpointed locally during an incomplete scan. Resuming the same observation IDs and metadata timestamps reuses checkpoints for at most six hours; mismatched, expired, malformed or non-public entries are queried again. The checkpoints are removed after the complete product map is saved, so the next fresh scan checks the archive again.
