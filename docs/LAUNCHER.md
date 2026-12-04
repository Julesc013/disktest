# Optional inventory launcher

The runtime remains directly usable as disktest.py. The optional standard-library launcher in tools/disktest_launcher.py shows advisory inventory before a bare interactive invocation. Explicit targets, help, version, doctor output, simulations and redirected calls skip automatic listing. Everything after the launcher's `--` delimiter is passed as separate, unchanged engine arguments; the engine receives the original stdin and determines the final exit status.

For a portable checkout, `python3 -I -S tools/disktest_launcher.py --` starts the ordinary workflow. `python3 -I -S tools/disktest_launcher.py -- --version` delegates directly to the engine. `--inventory` before the delimiter requests listing for another interactive invocation. No launcher action installs software, looks up updates or elevates privileges.

## Configuration and selection

`--config PATH` selects a bounded JSON configuration with schema 1. Fields are engine, interpreter, inventory (boolean), inventory_seconds (0.1–30, default 10), and an optional provider object containing explicit argv and ownership (`external` or `managed`). Relative engine/interpreter paths resolve against the configuration directory. External provider operands remain literal; its first executable path is explicit. Existing companion configuration and LSBLK_AUTO_CONFIG/LSBLK_AUTO_REAL are passed through unchanged to the selected provider.

An ordinary selected-provider failure can fall back to independently resolved native lsblk with explicit NAME,SIZE,TYPE columns, then a minimal kernel inventory. No output table is parsed for target selection or approval. The provider's width, formatting and output stream are not rewritten. The inventory budget includes all routes; at most two additional seconds are allowed for bounded stop observation after a deadline. Unknown activity blocks automatic engine startup.

## Process and privilege boundary

Inventory runs in a dedicated Linux launcher process. A subreaper retains custody of descendant processes even if they create a new session or close output pipes. Kernel waitpid state establishes whether child activity remains; bounded /proc observations identify owned PID/start-time pairs for signals. The optional Linux children file is not required. The engine is executed only after the inventory process tree is reaped. This covers local subprocess activity, not work that an arbitrary provider asks an unrelated service or remote machine to perform.

Ctrl+C during inventory requires a new explicit Yes before starting DiskTest. No defaults to a separate default-No Quit question; declining Quit returns to the pending continuation. TERM, HUP, terminal loss and unavailable input do not start the engine. Once the engine starts, its own supervised controls apply. A blocked kernel task can remain unresolved after bounded stop attempts; the launcher reports that state and refuses automatic replacement work.

An already elevated launcher skips convenience inventory and requires administrator-owned configuration, interpreter and runtime paths. It never evaluates a user alias/function or sources user startup files as root. The engine remains responsible for its privilege requirements and target/effect approval.

## Development status

The initial launcher implementation is covered by twelve focused checks, including real detached/closed-pipe children, timeout cleanup, natural completion, argv/stdin/status preservation and privilege/refusal controls. Shell-provider adoption and real interactive cancellation need the shell/installer acceptance increment before this integration is release-qualified. See WORK_0.9.0.md for current progress; this document does not certify a physical workshop configuration.
