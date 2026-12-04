# Product publication implementation checkpoint

The runtime and installer source must be bound to the same candidate test receipt. `run_suite_08.py` now records the top-level installer hash, and assembly, qualification and extracted-package verification reject missing/stale support-source identity. The standalone DiskTest package includes its installer while continuing to exclude the optional companion payload.

The existing immutable draft publication transaction is shared by product-specific routes. Stable DiskTest still requires exact `main`. A semantic prerelease requires its exact `release/disktest-VERSION` branch, explicit prerelease metadata and `make_latest=false`. Adaptive LSBLK requires its separate product tag/branch and can never become the repository's latest release. Existing tag, metadata and asset collisions remain errors; no replacement or tag movement was added.

Validation: 18 receipt methods, 23 existing publication methods and five new product-route methods pass on CPython 3.12.16, no skips. Product tests use synthetic local bytes and a fake GitHub service; they do not publish or assert a current remote release. New route tests cover exact source, prerelease mismatch, stable/companion latest isolation, and immutable tag/asset collisions. Actual product build/workflow/public download qualification remains pending.
