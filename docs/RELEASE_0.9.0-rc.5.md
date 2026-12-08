# DiskTest 0.9.0 RC 5

Linux prerelease for practical workshop evaluation. RC5 is the consolidated
adaptive-procedure, runtime, interface, evidence and delivery overhaul. It is
not a stable release or physical-drive/bench certification. Earlier release
tags and assets remain unchanged.

## What's new

- **One adaptive procedure:** ordinary HP/HPE drives use the common generic
  procedure with the full-read default; eligible selected/required HDD zeroing
  is available through the ordinary gates. EMC/Sun/3PAR specialist preservation
  permits eligible baseline/read/post work; local completion retains
  intended-system acceptance (TRANSFER, exit 4). Voluntary Preserve data
  restricts a generic proposal without waiving missing requirements.
- **Evidence and safety:** exact target/layout/current-use/geometry binding,
  optional structured SCSI capacity/protection observations, target-bound
  reviewed part classification and independently checked effect, coverage,
  authority and custody. Explicit unavailable requirements remain missing.
- **Backend resolution:** automatic, preferred and strict full-read selection;
  narrowly recognized, settled zero-I/O initialization rejection can use an
  equivalent permitted read. No automatic replay of an ambiguous mutation or
  silent downgrade of a strict request.
- **First use:** common journal-first advisory inventory (adaptive, stock,
  kernel, custom or none), per-route deadline, bounded settlement, blank
  target default, pagination, filtered/refreshable selector and layout warnings.
- **Review and control:** consistent Options/Details/Back/Help/quit, explicit
  selected/effective/origin values, preservation and operation/dependency
  preview, clear required gaps, retained native progress and current actor/
  recording status on Ctrl+C. Continued or unresolved activity is not paused.
- **Recording:** one shared invocation event sequence with protected log
  segments; independent display and None/Concise/Normal/Verbose/Debug file
  choices. Meaningful invocations default to Debug files; explicit None is
  retained. Machine JSON document and JSONL routes are separate. Recovery
  reuses settings in a new approved run, not prior authority or coverage.
- **Architecture:** narrow immutable operation context, canonical typed
  settings and observed capabilities, explicit command/actor/finalization
  owners, indexed retained observations, deferred unused startup owners and
  applied performance/stress checks.
- **Delivery:** four reproducible formats, managed read-only status,
  source-bound configuration discovery/template, isolated ordinary-user and
  administrator lifecycle tests, Bash/Zsh activation and separately owned
  companion. The README and guides describe the product, not development history.

## Download and run

Use Linux and Python 3.8 or newer (prefer a maintained interpreter).
Download the exact asset(s) below, then compare the SHA-256 digest against
`SHA256SUMS`. If you download all six files listed in that checksum file,
place them in one directory and run `sha256sum -c SHA256SUMS`.
A checksum is not a publisher signature.

**Recommended first try:** download the single `.pyz` file. For a persistent
workshop command, use the full source ZIP and the managed installer instead.
Each route uses the same authored application; the pyz is the single-file
Python distribution, not a self-contained Python interpreter.

| Route | Exact asset / example | Benefits and side effects / limitations |
| --- | --- | --- |
| **Single-file portable** | `DiskTest-0.9.0-rc.5.pyz`; run `python3 -I -S DiskTest-0.9.0-rc.5.pyz --simulate sata-ssd --plan-only --no-log` in its download folder. | Small, no extraction, installation or PATH change; keep one file. Still needs Python/native tools; real elevated use requires administrator-owned trusted paths. |
| **Full portable source** | Extract `DiskTest-0.9.0-rc.5-python.zip`; enter `DiskTest-0.9.0-rc.5-python/`; run `python3 -I -S disktest.py --simulate sata-hdd --interactive --no-log`. | All guides, installer, runtime, fixtures and build/validation resources. Larger; keep `disktest.py` and `disktest_core/` together. No installation. |
| **User-managed command** | From the extracted folder: `python3 -I -S install.py --scope user`; repeat with `--apply`. `"$HOME/.local/bin/disktest" --version`. | Normal user prefix; ownership/status/rollback; optional shell/PATH integration. Does not grant root access; do not elevate user-writable code. |
| **Custom / movable prefix** | From source: `python3 -I -S install.py --scope custom --prefix "$HOME/Scripts/disktools"` (or use `--scope portable`); review then add `--apply`. Run `"$HOME/Scripts/disktools/bin/disktest" --version`. | Explicit complete prefix, no alias required. Portable prefix may move on the same host if its recorded Python remains available; absolute shell hooks need reactivation. |
| **Workshop system command** | In a trusted administrator-controlled extracted folder, preview `sudo /usr/bin/python3 -I -S install.py --scope system`; repeat with `--apply`. Run `/usr/local/bin/disktest --version`. | Administrator-owned command and transaction records; no setuid, sudoers change or automatic updater. Requires appropriate administration and trust review. |
| **Python package / venv** | `disktest-0.9.0rc5-py3-none-any.whl`; `python3 -m venv "$HOME/disktest-venv"`, then `"$HOME/disktest-venv/bin/python" -m pip install --no-index --no-deps disktest-0.9.0rc5-py3-none-any.whl`. | Ordinary isolated Python environment; pip-owned lifecycle, not the managed installer's rollback. The console refuses elevated use. |
| **Rebuild from Python source** | `disktest-0.9.0rc5.tar.gz`; in the ordinary venv, `"$HOME/disktest-venv/bin/python" -m pip wheel --no-index --no-deps --no-build-isolation -w ./wheelhouse disktest-0.9.0rc5.tar.gz`. | Compact dependency-free backend for offline wheel building; needs a local packaging frontend. Install the rebuilt reviewed wheel into the ordinary venv. |

Installer previews do not write; apply modifies only the displayed managed
destinations. Read-only check: `python3 -I -S install.py status --scope user`.
Use the same scope/prefix and a verified selected installer for upgrade,
`recover`, `rollback` or `uninstall`; preview first. Unrelated/changed files
and separate logs/preferences are preserved. Consult the
[installation guide](INSTALLATION.md) for exact options and limitations.
The independent Adaptive LSBLK download is optional; no companion or native
package is silently installed by the normal DiskTest runtime.

All entry points accept `--help`, `--version`, `--doctor --no-log` and
`--simulate sata-hdd --interactive --no-log`. Simulation accesses no real drive.
For a real workshop test, use an administrator-controlled system command or
trusted isolated source/pyz, verify actual serial, label, current-use state,
geometry, work order and planned effects before approving. Ordinary tests can
erase all data, including those with a full-read default.
[Quick start](QUICKSTART.md) · [Workshop procedure](WORKSHOP_PROCEDURE.md) ·
[Settings and policy](SETTINGS_AND_POLICY.md) · [Actual terminal gallery](TERMINAL_GALLERY.md).

## Qualification and remaining limits

The release workflow rebuilds and verifies the exact published commit, all
required interpreter/userspace lanes, the source-bound screen register, package
identity and review register before staging and verifying the seven release
assets. `VALIDATION.json`, `DELIVERY_MANIFEST.json` and `SHA256SUMS` are the
exact release evidence, not the development version string. The integrated
reviewed runtime already executed 2,193 passing methods in each of eight
stable CPython 3.8–3.15 series and a separate 3.16.0a2 preview, all 43 synthetic
CLI scenarios per lane, 12 named Linux userspaces within their declared
scopes, 61 native regular-file checks, five applied RC4-paired performance
cases and a 52-check isolated administrator lifecycle. Native floor/ARM and
old-Python/macOS refusal, stream/ledger stress and actual capture review are
separately scoped.

- Linux device support is the current scope. Userspace images share a
  hosted kernel; reduced UBI fio/ext4 and SystemRescue fio availability,
  actual RHEL/SELinux, rescue boot and native non-Linux limits remain explicit.
- Full physical/controller/firmware/cache/persistence, concurrent bench and
  unassisted operator acceptance are outstanding; the 19-case/190-check
  physical template is intentionally unexecuted.
- No automatic format/PI/encryption change, unusual-format native surface
  backend, alternate ambiguous writer, remote fencing, universal hardware
  scheduler, or promise of constant-size complete history.
- Stable 0.9 and 1.0 remain separate versioned acceptance/publication gates.
  Report exact target-free or redacted hardware findings before approving
  stable deployment; another immutable candidate is warranted if needed.

See [qualification status](0.9.0/QUALIFICATION-STATUS.md),
[support boundaries](SUPPORT_MATRIX.md), the [roadmap](ROADMAP.md) and
[physical qualification](PHYSICAL_QUALIFICATION.md).
