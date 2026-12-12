# W7 continuing-boundary capture readiness green witness

Red local `d42a193f07afbe4a2fb5d0b76228ff3af67dc15d`, verified remote before changing the harness. Production Runner/terminal/control semantics are untouched.

The existing disposable Python boundary fixture now has an explicitly selected, finite release mode. It publishes its same actual advancing counter until the private fixture marker is created, with a 20-second worker deadline and existing 30-second native supervisor budget. Only after the capture observes the actual accepted same-attempt Resume message does it create the marker. No marker by the deadline makes the disposable worker return 2 instead of a false successful `WORKER_DONE`; a wrong/absent terminal signal still fails the authentic capture. Existing worker fixture modes and exact stdout/custody verification are otherwise unchanged.

- Delayed observer regression: actual 2.0 s delay after live status, now **passed** (3.166 s); the actual Ctrl+C, continuing worker and repeated Ctrl+C observations are retained, followed by normal same-attempt resume and settled result.
- Independent no-release timeout control: finite worker deadline returns 2 and emits no `WORKER_DONE`.
- `test_rc5_control_capture test_rc5_control_verification test_rc5_pause_status test_rc10_ui`: **51/51 passed** in 21.196 s.
- Actual `capture_control_rc5.py --text-only --case continuing-boundary-80x40 --case continuing-boundary-100x40`: 2 sessions, 4 actual replayed viewports. Separate `verify_case` passed both, checking artifact size/hash, native command, live worker/ownership observations, exact command result and raw-prefix replay including repeated Ctrl+C. Capture scope is a disposable Python worker; no drive, hardware quiescence or original failed-capture reinterpretation is claimed.

Final exact integrated control catalog still must be recaptured and independently verified.
