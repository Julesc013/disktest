# W7 real continuing-boundary capture readiness red witness

Intermediate exact integrated control attempt `8166fb3` failed the 100-column continuing-boundary journey. Terminal showed `^C` and then successful `FINAL_RESULT` with worker settled, `pause_requested=false`; there was no observed continuing-worker menu. A 1.6-second fixture lifetime was assumed by the harness. No evidence proves the production pause handler was broken; this is an unestablished observer/worker timing relationship.

Independent actual PTY regression `test_rc5_control_capture.ControlCaptureEvidenceTests.test_actual_boundary_capture_survives_delayed_harness_after_live_status` deliberately delays the harness by 2.0 seconds only after its authentic live-status observation. On unchanged control harness at local c42948a, actual worker completed at 1.638 seconds (return 0, actor terminated, pause_requested false), followed by the ETX. Capture failed as expected with `Missing 'Resume this run' in PTY output`. It did not create a false continuing-worker frame. 1 expected failure in 10.567 s. No physical I/O.

The correction should make the disposable boundary worker continue until an explicit observed resume and fixture release, within a finite worker deadline. No production signal/control shortcut, fabricated status, silently skipped case or unbounded wait is acceptable.
