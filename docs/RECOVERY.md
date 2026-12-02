# Source recovery for 0.8.2

Recovery checked on 2 December 2026.

The interrupted GitHub import left `dev` at `11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723`
with the historical 0.8.1 runtime and three recovery files. `main` was still the
initial repository commit. No GitHub release had been published.

The retained complete 0.8.1 development archive was recovered and checked:

| Input | Bytes | SHA-256 |
| --- | ---: | --- |
| `disktest-0.8.1-complete.zip` | 9,547,588 | `25362469984d968e24b2e5da4cde19f07107581a89338fd8bd53a5f82b8e1c29` |
| Original `disktest.py` | 611,066 | `aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1` |

The recovered runtime exactly matches the historical 0.8.1 runtime on `dev`.
That verified baseline supplies the source, tests, tools and documentation used
to complete 0.8.2. A previously reported complete 0.8.2 archive could not be
recovered or independently verified; it is not treated as a release input.

## Public source boundary

The original development archive also contained internal workshop records,
historical validation receipts and large generated preview sets. Those original
records are not part of this public repository. Field regression fixtures are
published only as explicitly anonymized derivatives, with their own corrected
content hashes and a description of what changed. Test outcomes must be
reproduced against the current source; old receipts do not certify 0.8.2.

Historical runtime commits remain in Git history. Their original recovery
metadata describes those historical versions, not the current package.
Release checksums and the package manifest are generated from the exact
release commit rather than maintained as a stale checksum of the working tree.

Recovery and software validation do not establish physical-drive qualification.
