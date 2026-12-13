"""Declarative case identities shared by capture and independent verification."""
KINDS = {
    'debug-step-80x40': ('cli-step', 80, ('stage', 'back', 'quit', 'resumed')),
    'debug-rejected-80x40': ('cli-reject', 80, ('rejected',)),
    'debug-active-80x40': ('worker-quit', 80, ('paused', 'quit', 'review', 'stopped')),
    'debug-skip-80x40': ('worker-skip', 80, ('paused', 'skipped')),
    'debug-eof-80x40': ('worker-eof', 80, ('paused', 'stopped')),
    'debug-timeout-80x40': ('worker-timeout', 80, ('deadline',)),
    'debug-sink-80x40': ('worker-sink', 80, ('failed', 'settled')),
    'debug-kernel-model-80x40': ('worker-kernel', 80, ('held', 'quit', 'stopped')),
    'debug-firmware-model-80x40': ('worker-firmware', 80, ('firmware', 'quit')),
    'debug-recovery-yes-80x40': ('recovery-accepted', 80, ('choice', 'remedy', 'conclusion')),
    'debug-recovery-no-80x40': ('recovery-declined', 80, ('choice', 'conclusion')),
    'debug-recovery-strict-80x40': ('recovery-strict', 80, ('strict', 'continuation', 'conclusion')),
}
INPUTS = ('tools/capture_extra_control_rc5.py', 'tools/control_finishing_spec.py', 'tests/test_rc5_control_finishing.py', 'tests/support/control_pty.py')
SCOPE = 'Actual CLI/control and owned test subprocesses; synthetic device or modelled actor only; no physical hardware qualification'
