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

`docs/` contains the deployed static website. Catalogues, SN associations, PNG stamps, calibrated FITS cutouts and spectrum JSON are gzip-compressed and encrypted with AES-256-GCM. A PBKDF2-SHA256 key is derived from the team username and password with 600,000 iterations. Each encrypted payload is bound to its resource path, and unchanged payloads keep stable content-addressed filenames. Decrypted images use temporary browser blob URLs; FITS downloads reproduce the original bytes.

GitHub serves the encrypted files publicly. This is client-side encryption, not server-side account access: it has no server login throttling, per-person permissions or remote session revocation. The derived key is kept only in the browser tab's session storage for up to 12 hours; sign-out clears it. Previously downloaded data cannot be revoked, and an old password can still unlock old encrypted Git history. Choose a strong, unique team password and use a fresh encryption generation when changing access policy. API keys, publishing tokens and the team password must never be committed.

Public output is validated with an explicit file allowlist. Every exported resource is decrypted and byte-checked before publication. Builds fail if any ready asset is missing or the site exceeds a conservative 950 MB size budget. Source data remain in the local cache; an unsuccessful build never replaces the live Pages deployment. GitHub Pages has a 1 GB published-site limit, so growing archives may eventually need a different storage layout.

## Local updates

```
.venv/bin/python pipeline/run_github_mac.py --check
/usr/bin/caffeinate -i .venv/bin/python pipeline/run_github_mac.py --publish
```

The updater downloads the daily TNS catalogue using locally stored bot access, checks public and restricted MAST metadata, generates/reuses image cutouts and colour previews, updates the all-redshift spectral catalogue, and refreshes HISS cross-links. Restricted images remain metadata-only until MAST confirms public access. It then encrypts the completed archive and publishes the generated site to `main:/docs`. Publication requires a local GitHub credential with access to the repository and Pages configuration; it is never uploaded to the site.

The Mac schedule is installed separately after a verified publication and confirmation that the obsolete cloud task is paused. It runs at 06:00 Hawaii time and checks for a missed daily update when the user logs in. A completed daily refresh is not repeated at login. The website remains available when the Mac is asleep or off; new data wait for its next successful run. Inspect `local/github-status.json`, `local/github-publication.json` and `local/logs/` for local operation status. These files are ignored by Git.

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

The image catalogue selects reported z < 0.02. The spectra catalogue searches all redshifts and opens with the same nearby filter. TNS is supplemented by historical OSC and SIMBAD records. Missing redshifts, unclassified objects and incomplete historical catalogues limit the sample; archive footprint coverage is not a confirmed SN detection.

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

Large calibrated-image metadata requests use a complete MAST observation-ID index followed by bounded ID-range batches. Every batch must return exactly the expected IDs, and the combined result must pass the row-count and uniqueness checks. This avoids both large-request timeouts and unstable offset pagination.
