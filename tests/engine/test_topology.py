"""A05/A06/A11, synthetic block graph and mount namespace fixtures."""
from dataclasses import replace
from unittest import TestCase


class Topology(TestCase):
    def graph(self):
        from disktest.topology import Block, Edge, Topology
        primary, dependent, other = (8, 0), (8, 1), (8, 16)
        return Topology(
            (Block(primary, 4, "SAS-A", True), Block(dependent, 4, "SAS-A-part1", False),
             Block(other, 8, "SATA-B", True)),
            (Edge(dependent, primary, "partition"),), (), True,
        )

    def test_mountinfo_deduplicates_kernel_identity_and_requires_complete_rows(self):
        from disktest.topology import mounted_objects
        body = ("31 20 8:1 / /jobs\\040test rw shared:7 - ext4 /dev/alias rw\n"
                "32 31 8:1 /part /nested rw newtag:value - ext4 /dev/sda1 rw\n"
                "33 20 0:9 / /proc rw - proc proc rw\n")
        self.assertEqual(mounted_objects(body), frozenset({(8, 1), (0, 9)}))
        for invalid in (body + "bad\n", body.replace("20 8:1", "20 8:-1"),
                        body.replace("33 20", "31 20"), body.replace(" - ext4", " ext4")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                mounted_objects(invalid)

    def test_independent_unmounted_partition_layout_is_eligible(self):
        from disktest.topology import admit
        graph = self.graph()
        scope = admit(graph, (8, 0))
        self.assertEqual(scope.device, (8, 0))
        self.assertEqual(scope.instance, 4)
        self.assertEqual(scope.dependants, ((8, 1),))
        with self.assertRaises(PermissionError):
            admit(graph, (8, 1))

    def test_holder_mount_swap_and_log_backing_are_separate_reasons(self):
        from disktest.topology import Block, Edge, Use, admit
        graph = self.graph()
        mapper = (253, 2)
        child = (8, 1)
        layered = replace(graph, blocks=graph.blocks + (Block(mapper, 50, "mapper", False),),
                          edges=graph.edges + (Edge(mapper, child, "holder"),))
        for busy, reason in ((layered, "holder"),
                             (replace(graph, uses=(Use(child, "mount"),)), "mount"),
                             (replace(graph, uses=(Use(child, "swap"),)), "swap"),
                             (replace(layered, uses=(Use(mapper, "records"),)), "records")):
            with self.subTest(reason=reason), self.assertRaisesRegex(PermissionError, reason):
                admit(busy, (8, 0))
            self.assertEqual(admit(busy, (8, 16)).instance, 8)

    def test_incomplete_and_conflicting_graphs_never_admit(self):
        from disktest.topology import Block, Edge, admit
        graph = self.graph()
        for unsafe in (
                replace(graph, complete=False),
                replace(graph, complete=1),
                replace(graph, edges=graph.edges + (Edge((8, 0), (8, 1), "holder"),)),
                replace(graph, edges=graph.edges + (Edge((8, 2), (8, 1), "holder"),)),
                replace(graph, blocks=graph.blocks + (Block((8, 2), 4, "SAS-A", True),)),
                replace(graph, blocks=graph.blocks + (Block((8, 1), 4, "duplicate", False),)),
        ):
            with self.subTest(unsafe=unsafe), self.assertRaises((ValueError, PermissionError)):
                admit(unsafe, (8, 0))

    def test_mounted_replacement_or_stale_instance_cannot_inherit_admission(self):
        from disktest.topology import Use, admit, recheck
        graph = self.graph()
        approved = admit(graph, (8, 0))
        self.assertEqual(recheck(graph, approved), approved)
        recycled = replace(graph, blocks=(replace(graph.blocks[0], instance=5),) + graph.blocks[1:])
        child = replace(graph, uses=(Use((8, 1), "mount"),))
        recycled_child = replace(graph, blocks=(graph.blocks[0], replace(graph.blocks[1], instance=6), graph.blocks[2]))
        for new in (recycled, child, recycled_child):
            with self.subTest(new=new), self.assertRaises(PermissionError):
                recheck(new, approved)

    def test_shared_holder_propagates_every_use_to_both_roots_in_either_edge_order(self):
        from disktest.topology import Block, Edge, Use, admissions
        graph = self.graph()
        left, right, sibling = (8,0), (8,16), (8,32)
        shared, top = (253,0), (253,1)
        graph = replace(graph,
                        blocks=graph.blocks+(Block(sibling,5,"idle",True), Block(shared,6,"pool",False),
                                             Block(top,7,"encrypted",False)),
                        edges=graph.edges+(Edge(shared,(8,1),"holder"),Edge(shared,right,"holder"),
                                           Edge(top,shared,"holder")),
                        uses=(Use(shared,"records"),Use(top,"mount"),Use(top,"swap")))
        for edges in (graph.edges, tuple(reversed(graph.edges))):
            lookup = admissions(replace(graph,edges=edges))
            for disk in (left,right):
                with self.assertRaisesRegex(PermissionError,"holder, mount, records, swap"):
                    lookup(disk)
            self.assertEqual(lookup(sibling).dependants,())
