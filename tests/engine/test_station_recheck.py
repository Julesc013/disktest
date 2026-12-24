"""W14-03/04 A09/A17/A18. Diagnostics cannot revive an adverse recheck."""
from unittest import TestCase
from unittest.mock import Mock

from disktest.evidence import observer
from .test_direct_order import prepare
from .test_linux_station import connected, NO_VERIFY
from .test_sat_order import disk, identify, open_order, pages, threshold


class Recheck(TestCase):
    def reject(self, order, image, replies, key, changed, hook):
        ui = prepare(order,"verify",tail=True)
        original = replies[key]
        replies[key] = changed
        trace = Mock()
        if hook:
            callback = trace.commands.observe if hook=="count" else trace.event
            callback.side_effect = OSError("observer lost")
        token = observer.set(trace)
        try:
            with self.assertRaises((OSError,ValueError)):
                order.start(ui,ui.preview)
        finally:
            observer.reset(token)
            replies[key] = original
        if hook:
            callback.assert_called_once()
        else:
            trace.event.assert_called_once()
            row = trace.event.call_args.kwargs["batch"]
            self.assertEqual(row["phase"], "recheck")
            self.assertIn(changed.hex(), [r[2 if key=="status" else 1] for r in row["replies"]])
        self.assertFalse(order.owner._active)
        with self.assertRaises(PermissionError):
            order.start(ui,ui.preview)
        self.assertIsNone(order.session)
        self.assertFalse(any(image.read_bytes()))

    def test_sas_support_change_precedes_diagnostics(self):
        for hook in ("count", "event", None):
            with self.subTest(hook=hook), connected() as (order,image,lease,state,issued):
                self.reject(order,image,state,"supported",NO_VERIFY,hook)

    def test_sat_health_and_identity_precede_diagnostics(self):
        for key,changed in (("log-3",pages(pending=1)[1]), ("status",threshold()),
                            ("identify",identify(32,serial="Other"))):
            for hook in ("count", "event", None):
                with self.subTest(key=key,hook=hook), disk() as (host,root,image,_,data,issued), \
                        open_order(host,root) as order:
                    self.reject(order,image,data,key,changed,hook)
