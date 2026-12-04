# Independent companion distribution

Adaptive LSBLK is an independent optional product. The original lsblk-auto-2.0.zip and all 30 members in adaptive-lsblk-2.0/ are preserved byte-for-byte. The outer distribution label is 2.0.0; its runtime remains 2.0. The matching tag is adaptive-lsblk-v2.0.0, and companion releases must not replace DiskTest's latest-release pointer.

Run `python3 -B tools/verify_companion.py` from the repository root to verify the frozen archive, member catalog and runtime. Do not regenerate the original golden fixtures or modify the original README. Its standalone alias-replacement instructions describe the original manual setup. The integrated installer uses reuse-first selection and independent product ownership instead; current integration instructions are maintained outside the frozen directory.

DiskTest does not import this renderer, control its configuration or require its installation. Existing providers, older versions and local modifications remain externally owned when selected. DiskTest updates and removal must not replace or remove that provider. Normal startup performs no network lookup, repair or upgrade.
