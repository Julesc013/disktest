# RC5 implementation checkpoint

6 December 2026 (AEDT). Active development, not releasable.

## Intake (WP00)

- Recovered clean dev `e6c5fad47e5e244878a9668879b948d746dbd13e`;
  tree `ea9e8da0366eeabad4a866b49ec90f0ff9da99e9`.
- Remote main and v0.8.5 both `bb5dda89f516231fb27edff3dd56f7c3e63a52c2`.
  RC4 tag `ab611498f3c0c3a3e660eca3ac373bc44a391170`; no RC5 tag or release branch.
- Read the live development instructions, RC5 design, work gates, fixture and fio amendments.
  Main runtime merge triggers stable publication; RC5 must use the separate immutable
  candidate route. Do not create a candidate branch until its software gates are met.
- Version owner advanced to RC5; reviewed RC1–RC4 and RC5 settings readers, including
  0.8.5 migration, remain explicit. Unknown/future producer versions remain rejected.
  No schema/approval/coverage expansion.
- Direct push cannot authenticate from the checkout. Sync exact committed trees through
  the authorized repository connector with expected-head verification; do not force-push.
- Known stale gallery, missing full fresh qualification, HP/HPE policy ambiguity,
  and external hardware/operator acceptance remain open.

Next: independent red/positive F01–F04 controls, then F19. Record source-bound outcomes
and outstanding gates before advancing any requirement. No real storage targets tested.

Validation: `python3 -I -S -B disktest.py --version` returned RC5; `python3 -B -m unittest discover -s tests -p test_rc4_contracts.py` ran 13 methods, all passed (Python 3.12.16).
