"""A20/A28. A successful process exit alone cannot prove a full transfer."""
import json
from unittest import TestCase


class StreamControls(TestCase):
    def test_only_exact_whole_file_tool_counts_with_the_correct_direction(self):
        from .measure_streams import counted, MIB
        size = 64*MIB
        for action in ("read","write"):
            counts = {key:{"io_bytes":size if key==action else 0} for key in ("read","write")}
            job = dict(counts,error=0)
            def fio(*jobs):
                return counted("fio", action, size, json.dumps({"jobs":jobs}), "")
            self.assertTrue(fio(job))
            self.assertFalse(fio(job,job))
            self.assertFalse(fio(dict(job,error=1)))
            for bad in ([size-4096,0],[size+4096,0],[size,1],[0,size],[True,0]):
                work = dict(job)
                for key,n in zip((action,"write" if action=="read" else "read"),bad):
                    work[key] = {"io_bytes":n}
                self.assertFalse(fio(work))
            text = "%d bytes (67 MB, 64 MiB) copied, 0.1 s, 670 MB/s\n" % size
            self.assertTrue(counted("dd",action,size,"",text))
            for bad in ("",text+text,text.replace(str(size),str(size-4096))):
                self.assertFalse(counted("dd",action,size,"",bad))

    def test_one_invocation_names_only_the_fixture_and_never_creates_it(self):
        from .measure_streams import arguments, MIB
        for size in (64,1024):
            for bs in (8,16,32,64,size):
                for tool in ("dd","fio"):
                    for mode in ("read","write"):
                        args = arguments(tool,mode,size*MIB,bs*MIB)
                        self.assertIn(("bs=" if tool=="dd" else "--bs=")+str(bs*MIB),args)
                        self.assertEqual(sum(x.endswith("=image") for x in args),1)
                        if tool=="fio":
                            self.assertIn("--size="+str(size*MIB),args)
                            self.assertIn("--allow_file_create=0",args)
                            self.assertIn("--numjobs=1",args)
                            self.assertEqual("--readonly" in args,mode=="read")
                        elif mode=="write":
                            self.assertIn("conv=fdatasync,notrunc,nocreat",args)
                        self.assertFalse(any("/dev/" in x for x in args))
