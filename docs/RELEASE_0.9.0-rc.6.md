# DiskTest 0.9.0 RC 6

Linux prerelease for workshop evaluation. This release carries the complete
adaptive-procedure, runtime, interface, logging and packaging overhaul from
RC5, with the completion fixes below. RC5 remains available unchanged.

## Changes since RC5

- **Recovery that survives the update:** RC6 reads its own and reviewed RC5
  settings records, preserving data-preservation and strict read-engine choices.
  Restored settings still require fresh target review and approval; completed
  coverage and execution authority are never imported.
- **Complete successor qualification:** startup, native-control, delivery-route,
  screen and administrator-installation checks now follow the current version.
  RC6 cannot silently skip checks that previously named only RC5. Captures must
  bind the actual runtime and generators.
- **Safer package generation:** every generated destination is checked before
  writing; tracked-output collisions refuse before overwriting files. Compact
  formats read their actual inputs without rereading the entire audit bundle.
  The four distribution formats and full evidence remain available.
- **Permanent installation evidence:** the published validation includes the
  disposable administrator-owned installation, upgrade, rollback, downgrade
  and removal rehearsal, bound to the exact candidate and delivered ZIP.
- **Clear completion and use:** corrected stale RC5 publication status,
  retained its original download-verification receipt, consolidated the current
  roadmap and added explicit portable/install/staging instructions. Release
  links point to this exact source version.
- **Verification after publication:** a separate job downloads the public
  assets afresh, checks their identities, independently rebuilds the delivery,
  exercises safe entry points and confirms RC5 remains unchanged. Its retry
  does not republish the release.

## Download and use

Use **Linux and Python 3.8 or newer**. A maintained interpreter is preferable.
Native storage utilities are required for their corresponding real operations;
they are not bundled or installed silently. The simulator needs no drive.

**Quickest start:** download `DiskTest-0.9.0-rc.6.pyz` and `SHA256SUMS` into the
same folder. Verify the matching checksum, then run:

```sh
sha256sum --ignore-missing -c SHA256SUMS
python3 -I -S DiskTest-0.9.0-rc.6.pyz --simulate sata-hdd --interactive --no-log
```

The checksum command verifies the listed assets present in that folder; the
checksums establish byte identity, not an independent publisher signature.
The `.pyz` is the all-in-one Python application. It still needs an installed
Python interpreter. The source ZIP's `disktest.py` is a launcher and must stay
with its `disktest_core/` directory.

| Route | Asset and exact example | Benefits, side effects and limitations |
| --- | --- | --- |
| **One-file portable** | `DiskTest-0.9.0-rc.6.pyz`; try the simulation above, or use [portable real-work staging](#portable-file-for-real-work) below. | Small and movable; no extraction or managed installation. Elevated real work needs an administrator-owned copy. No PATH change; native tools required; normal runs create logs. |
| **Full portable source** | Extract `DiskTest-0.9.0-rc.6-python.zip`; enter `DiskTest-0.9.0-rc.6-python`; run `python3 -I -S disktest.py --simulate sata-hdd --interactive --no-log`. | Readable modules, installer, operator guides, fixtures and retained evidence. Larger complete audit bundle; keep the folder together. No installation. |
| **Command for your account** | Inside the extracted folder: `python3 -I -S install.py --scope user`; review, then repeat with `--apply`. Run `"$HOME/.local/bin/disktest" --version`. | Managed files and transaction history under `~/.local`; optional shell activation. Does not grant administrator access; user-owned installed code cannot be elevated. |
| **Custom folder** | `python3 -I -S install.py --scope custom --prefix "$HOME/Scripts/disktools"`; review, then repeat with `--apply`. Run `"$HOME/Scripts/disktools/bin/disktest" --version`. | Explicit destination with managed rollback/removal. Setup writes only the displayed owned destinations; no alias is required. |
| **Movable installed prefix** | Use the custom example with `--scope portable --prefix "$HOME/disktools"`. | Move the entire prefix on the same host. The recorded Python path must remain valid; absolute shell hooks need reactivation after moving. |
| **Workshop system command** | Use the complete administrator-owned staging example below, then `/usr/local/bin/disktest --version`. | Trusted system command and managed lifecycle; requires administrator setup. No setuid helper, sudoers change or automatic updater. |
| **Wheel in a venv** | `python3 -m venv "$HOME/disktest-venv"`, then `"$HOME/disktest-venv/bin/python" -m pip install --no-index --no-deps disktest-0.9.0rc6-py3-none-any.whl`. | Isolated Python package; pip owns installation/removal. The console refuses elevated use; this route has no managed-installer rollback. |
| **Rebuild a Python wheel** | In that venv: `"$HOME/disktest-venv/bin/python" -m pip wheel --no-index --no-deps --no-build-isolation -w ./wheelhouse disktest-0.9.0rc6.tar.gz`. | Compact source and dependency-free build backend. Creates a wheel without installing it; requires an already available packaging frontend. |

Installer commands preview by default. `--apply` performs the displayed
changes. Read-only status uses the same scope/prefix, for example
`python3 -I -S install.py status --scope user`. Recovery, rollback and uninstall
preserve unrelated files and separate logs/preferences; the
[installation guide](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/INSTALLATION.md)
describes exact commands and ownership/conflict rules.

### Portable file for real work

First verify the downloaded `.pyz` against its published SHA-256 and establish
that you trust its source. From that download folder, create an
administrator-owned copy and check it using the isolated system interpreter:

```sh
disktest_pyz="$PWD/DiskTest-0.9.0-rc.6.pyz"
disktest_portable=$(sudo mktemp -d /opt/disktest-portable.XXXXXX) &&
sudo install -o root -g root -m 0644 -- "$disktest_pyz" "$disktest_portable/disktest.pyz" &&
sudo /usr/bin/python3 -I -S "$disktest_portable/disktest.pyz" --version &&
sudo /usr/bin/python3 -I -S "$disktest_portable/disktest.pyz" --doctor --no-log
```

This leaves one persistent directory and application file under `/opt`;
record `disktest_portable` for later use. There is no PATH edit, shell hook or
managed installation/rollback history. Python and the appropriate native
utilities must already be installed. These setup checks do not test a drive.

When ready for an authorized real procedure, start the interactive workflow:

```sh
sudo /usr/bin/python3 -I -S "$disktest_portable/disktest.pyz"
```

Review the actual serial, current use, work order and planned effects before
approving Start. Normal runs enable activity logging; review its destination
and recording choice. Keep the application and its parent directories
administrator-owned; a user-writable Downloads copy cannot be elevated.

### First system installation from a downloaded ZIP

First verify the published ZIP's SHA-256 and establish that you trust its
source. From the folder containing that verified archive:

```sh
disktest_archive="$PWD/DiskTest-0.9.0-rc.6-python.zip"
disktest_stage=$(sudo mktemp -d /opt/disktest-install.XXXXXX) &&
sudo /usr/bin/python3 -I -S -m zipfile -e "$disktest_archive" "$disktest_stage" &&
disktest_source="$disktest_stage/DiskTest-0.9.0-rc.6-python" &&
sudo /usr/bin/python3 -I -S "$disktest_source/install.py" --scope system
```

Review that preview, then apply and check the installed command:

```sh
sudo /usr/bin/python3 -I -S "$disktest_source/install.py" --scope system --apply
/usr/local/bin/disktest --version
/usr/local/bin/disktest --doctor --no-log
```

The staging directory remains under `/opt` for later use of that exact
installer. The managed command is installed under `/usr/local`. This setup
does not test a drive or install native packages or the optional Adaptive
LSBLK companion. For an authorized real procedure, run
`sudo /usr/local/bin/disktest` and review the actual serial, current use,
geometry, work order and planned effects before explicit approval.

**Normal qualification can erase data.** A full-read default still permits
other applicable temporary metadata/sample writes. Ordinary HP/HPE uses the
common generic procedure with a full-read default; selected/required HDD
zeroing remains available through ordinary gates. Specialist EMC/Sun/3PAR
preserves contents and retains intended-system acceptance. Preserve data
restricts operations without waiving missing required evidence.

## Validation and work still requiring a real bench

`VALIDATION.json`, `DELIVERY_MANIFEST.json` and `SHA256SUMS` bind the actual
release commit and delivered assets. Publication requires the complete
reviewed software matrix, source-bound terminal evidence, native disposable
file checks, applied software performance budgets, package rebuilds and
managed lifecycle evidence. The separate public-download job verifies the
published result and records preservation of earlier releases.

Physical-drive/controller/firmware/cache persistence, hotplug and concurrent
bench behavior, unassisted operator acceptance, booted rescue systems and
company/work-order acceptance remain open. The 19-case/190-check physical
template remains explicitly unexecuted. Linux userspace containers share the
host kernel; reduced-tool lanes have their stated scope. Software evidence
does not establish those physical or operational results. Stable publication
requires its separate acceptance record.

[Quick start](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/QUICKSTART.md)
· [Workshop procedure](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/WORKSHOP_PROCEDURE.md)
· [Settings](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/SETTINGS_AND_POLICY.md)
· [Terminal gallery](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/TERMINAL_GALLERY.md)
· [Qualification](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/0.9.0/QUALIFICATION-STATUS.md)
· [Roadmap](https://github.com/Julesc013/disktest/blob/v0.9.0-rc.6/docs/ROADMAP.md)
