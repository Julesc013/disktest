# Optional inventory launcher

**Historical reference for earlier releases.** For DiskTest 0.9 RC14, see [start the application](../README.md#try-it-without-a-drive) and [inspect Linux metadata](../README.md#inspect-linux-metadata).

The complete source directory, portable pyz and installed command enter the common runtime. A regular bare invocation selects the journal before internal drive inventory. The optional tools/disktest_launcher.py provides separately requested advisory inventory. The engine receives the original stdin, literal arguments and final exit status.

For a portable checkout, `python3 -I -S tools/disktest_launcher.py --` starts the ordinary workflow. `python3 -I -S tools/disktest_launcher.py -- --version` delegates directly to the engine. `--inventory` before the delimiter requests listing for another interactive invocation. No launcher action installs software, looks up updates or elevates privileges.

**Common startup inventory:** The runtime supports `--inventory auto|adaptive|stock|kernel|custom|none` and a five-second default per-advisory-route deadline, after journal setup and before a blank-default selector. Auto selects the code-defined trusted native system lsblk using the actual terminal width and supported columns; kernel metadata is the bounded fallback after settlement. Adaptive is no longer an implicit Auto provider. Adaptive/custom advisory programs use the separate ordinary-account bounded provider supervisor, not the storage runner. The older explicit launcher below retains its separate ten-second custody contract and may perform a separate listing. The installed launcher records an independent advisory default and skips duplicate core Auto listing after an ordinary-account explicit legacy advisory attempt. An elevated invocation skips that legacy provider, not the core default. The common provider has independently qualified literal arguments, stream retention, fallback and settlement; actual delivered-route evidence is retained in the qualification record. Do not treat an advisory observation as a physical eligibility check.

## Configuration and selection

`--config PATH` selects a bounded JSON configuration with schema 2 (schema 1 remains readable). Fields are engine, interpreter, inventory (legacy listing Boolean), core_inventory (auto or none), inventory_seconds (0.1–30, default 10), and an optional provider object containing explicit argv and ownership (`external` or `managed`). Schema 1 has no core preference, so its core defaults to Auto. Core precedence is an explicit engine flag, saved preference, then launcher default; an Auto choice means native stock, not the companion. A convenience marker suppresses only the advisory table; it is not a custody receipt. Relative engine/interpreter paths resolve against the configuration directory. External provider operands remain literal; its first executable path is explicit. Existing companion configuration and LSBLK_AUTO_CONFIG/LSBLK_AUTO_REAL are passed through unchanged to the selected provider.

An ordinary selected-provider failure can fall back to independently resolved native lsblk with explicit NAME,SIZE,TYPE columns, then a minimal kernel inventory. No output table is parsed for target selection or approval. The provider's width, formatting and output stream are not rewritten. The inventory budget includes all routes; at most two additional seconds are allowed for bounded stop observation after a deadline. Unknown activity blocks automatic engine startup.

## Process and privilege boundary

Inventory runs in a dedicated Linux launcher process. A subreaper retains custody of descendant processes even if they create a new session or close output pipes. Kernel waitpid state establishes whether child activity remains; bounded /proc observations identify owned PID/start-time pairs for signals. The optional Linux children file is not required. The engine is executed only after the inventory process tree is reaped. This covers local subprocess activity, not work that an arbitrary provider asks an unrelated service or remote machine to perform.

Ctrl+C during inventory requires a new explicit Yes before starting DiskTest. No defaults to a separate default-No Quit question; declining Quit returns to the pending continuation. TERM, HUP, terminal loss and unavailable input do not start the engine. Once the engine starts, its own supervised controls apply. A blocked kernel task can remain unresolved after bounded stop attempts; the launcher reports that state and refuses automatic replacement work.

An already elevated legacy launcher skips its external convenience inventory and requires administrator-owned configuration, interpreter and runtime paths. It never evaluates a user alias/function or sources user startup files as root. The engine remains responsible for its privilege requirements and target/effect approval.

## Qualification

Launcher, installer, shell fixtures and the fresh package matrix exercise argument/stream preservation, custody, bounded timeout, cancellation and scoped activation. See the candidate validation attachment for actual interpreter and package outcomes.
