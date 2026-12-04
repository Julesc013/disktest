# 0.9 native runtime qualification

This is software/process evidence from disposable regular files. It does not establish physical-drive reliability, controller/cache persistence, hotplug safety or hardware pause. The production runtime remains a single Python file with standard-library dependencies; fio/libaio are external native test tools.

## Qualified contract

Production fio builders require `numjobs=1`, `thread=1`, exact finite byte ranges, a code-owned engine, direct I/O and no implicit file creation. The validator rejects workloads without explicit thread mode. The pre-plan capability observation must identify Flexible I/O Tester and its native thread option. Runner uses a private session, inherited target/ownership descriptors, observation of every task and actual group/output settlement before completion. Tests of these native contracts use the production Runner, without a test process-model override.

The native pause tests add a validator-permitted rate solely to keep the disposable operation active long enough to observe it. They first witness a native O_DIRECT open of the exact regular-file inode, then increasing read submissions, zero increase during observed userspace suspension, and renewed submissions after resume. They make no inference about completion of previously queued kernel I/O or media persistence.

| Test in `tests/test_native_runtime_090.py` | Observed result and scope |
|---|---|
| libaio exact coverage | Production read jobs complete exact MiB main range plus 512/4096-byte tail. SATA automatic depth 8, NVMe automatic depth 16, explicit depths 1 and 64 remain exact; the read leaves bytes unchanged. This validates configured depths and coverage, not attainment of a particular concurrent queue depth or a performance claim. |
| libaio pause/resume | Direct native target open precedes positive read activity. Submission count stays unchanged during observed pause, increases after resume, and terminal cancellation remains incomplete. Actual inherited pin and cooperative-lock descriptor identities match the controller. |
| fio leader SIGKILL | The configured threaded job has no surviving task/group after the leader is killed. The real negative native status is retained; no range is credited. |
| controller SIGKILL | The actual fio worker continues submitting reads and retains the inherited cooperative lock after its controller is killed. Cleanup signals only the recorded PID/start-tick identity, then verifies group exit and lock reacquisition. This is a measured supported-worker property, not a promise of custody after every member is killed. |
| explicit io_uring | This host rejects native `io_queue_init` with errno 1 (`Operation not permitted`), reports zero read/write bytes, and produces no coverage. The test accepts either exact successful coverage on a permitting host or that tightly checked native initialization boundary; a generic error cannot pass. Runner does not invent another workload. |

`tests/test_runtime_090.py` separately covers psync read, zero-pattern comparison and write/CRC verification with exact main/tail coverage, plus native submission pause and typed terminal evidence. Existing PTY native dd/fio controls remain in `tests/test_runner_07.py`.

## Tool provenance

| Input | Identity |
|---|---|
| Interpreter | Python 3.12.16 |
| Compiler | Debian GCC 14.2.0-19 |
| Kernel / architecture | Linux 6.18.64 / x86_64 |
| fio source archive supplied to this session | fio 3.39; SHA-256 `e2f4ff137061b44ceb83a55eb9ca8856fe188db6d9b00cb59f8629c9162afe0a` |
| libaio source | [Debian source archive, version 0.3.113](https://deb.debian.org/debian/pool/main/liba/libaio/libaio_0.3.113.orig.tar.gz); SHA-256 `2c44d1c5fd0d43752287c9ae1eb9c023f04ef848ea8d4aafa46e9aedb678200b` |
| fio binary with local static libaio | SHA-256 `6b2ecee4d07c114a2aa2417f716a0c00270e4815c80c2a0cfe77e530bb4e23b4`; configure reports Linux AIO support yes; native engine inventory includes psync, libaio and io_uring |

The earlier no-libaio fio binary remains a separate audited tool and was not overwritten. The libaio source was fetched through ordinary HTTPS, built in a private test prefix with `ENABLE_SHARED=0`, and supplied to fio through an include path and linker path. fio was configured with `--disable-native`, then built with `make -j2`; this avoids a runtime `LD_LIBRARY_PATH` dependency for the locally added libaio. Other shared dependencies remain those installed on this test host. Tool binaries are not added to the DiskTest release.

Reproduce with installed native fio (including libaio), or place the verified native binary under an explicit tool tree's `usr/bin/fio`:

```sh
DISKTEST_NATIVE_TOOL_ROOT=/absolute/path/to/tool-tree \
  python3 -B -m unittest discover -s tests -p test_native_runtime_090.py -v
```

Final focused run: five methods passed, zero errors and zero skips. The raw host io_uring response remains unavailable-host evidence, not an asynchronous io_uring completion claim. Earlier attempts included a fixture source-string formatting error; it was corrected before this passing run. The exact committed integrated source still needs the complete source-bound release gates.
