"""W14-03/05 · A14/A21/A28. Reserve actual storage, independent of drive capacity."""
import errno
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from disktest import evidence
from .test_segments import dispatch
from .test_station_picker import bench


class LargeOrders(TestCase):
    def test_one_hundred_tb_has_no_descriptor_per_mib_or_assumed_free_space(self):
        with bench() as (host,root,disk,image,phy):
            (disk/"size").write_text(str(100_000_000_000_000//512)+"\n")
            row, station = host.select(host.refresh(),1)
            needed = station.evidence_bytes
            self.assertGreater(needed,256<<20)
            self.assertLess(needed,512<<20)
            with TemporaryDirectory() as where:
                space = SimpleNamespace(f_frsize=4096,f_bavail=(needed+4095)//4096)
                with patch("os.fstatvfs", return_value=space):
                    evidence.check_storage(where,needed,0)
                    with self.assertRaises(PermissionError):
                        evidence.check_storage(where,needed,1)
                self.assertFalse(list(Path(where).iterdir()))

    def test_growth_only_for_an_explicitly_reserved_single_file(self):
        with TemporaryDirectory() as where:
            for reserve, segments in ((False,1),(True,2)):
                with self.assertRaises(ValueError), evidence.new_journal(
                        where,limit=8192,segments=segments,reserve=reserve,grow=True):
                    self.fail("unreserved or ambiguous growing journal")
            with evidence.new_journal(where,limit=8192,reserve=True,grow=True) as store:
                for i in range(1,2601):
                    final = dispatch(store,i)
                store.require_reservation(where)
                self.assertGreater(final.end,1<<20)
                self.assertFalse(store._future)
                self.assertEqual(len(list(Path(where).iterdir())),1)
            state = evidence.replay(where,final,collect=False)
            self.assertTrue(state.verified,state.problem)
            self.assertEqual(state.history.last.ticket,2600)

    def test_failed_extension_and_same_length_change_never_acknowledge_another_intent(self):
        for attack in ("full","changed"):
            with self.subTest(attack=attack), TemporaryDirectory() as where, evidence.new_journal(
                    where,limit=4096,reserve=True,grow=True) as store:
                first = dispatch(store,1)
                allocate = evidence._allocate
                def extend(fd, size):
                    if attack=="full":
                        raise OSError(errno.ENOSPC,"simulated full storage")
                    allocate(fd, size)
                    with open(Path(where)/evidence.EVIDENCE_NAME,"r+b") as stream:
                        stream.write(b"!")

                with patch.object(evidence,"_allocate",side_effect=extend) as expansion:
                    with self.assertRaises(evidence.JournalUncertain):
                        for i in range(2,20):
                            dispatch(store,i)
                    expansion.assert_called_once()
                self.assertFalse(store.history.outstanding)
                self.assertEqual(evidence.replay(where,first,collect=False).verified, attack=="full")
                with self.assertRaises(evidence.JournalUncertain):
                    dispatch(store,21)
