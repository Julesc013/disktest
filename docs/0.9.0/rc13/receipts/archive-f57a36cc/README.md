# RC13 archive decision · 19 December 2026

**Failed qualification. For simulation and historical comparison only.** RC13 can erase a device even when the selected surface operation is Read. Do not use these files to qualify real drives. Earlier RC12 acceptance remains suspended.

The maintainer requested preservation of [the unmodified development tip](https://github.com/Julesc013/disktest/tree/f57a36cc15bc15c604267685e5ee5c15dfbd0603). The [review](review.json) distinguishes a known-defect archive from a normal qualification. The [addendum](archive-addendum.json) identifies the six reproducible files, their sizes, hashes and limited purpose. No software gate is signed off. There is no passing validation asset. The original [register](https://github.com/Julesc013/disktest/blob/f57a36cc15bc15c604267685e5ee5c15dfbd0603/docs/0.9.0/rc5/RELEASE-READINESS.json) remains open.

- [Verify](https://github.com/Julesc013/disktest/actions/runs/49962618385) failed on the same narrow progress display assertion in nine interpreter jobs. Twelve Linux userspace jobs passed. Assembly was skipped. See the [hosted excerpts](hosted.json) and [focused checks](focused.txt).
- On an HPE SSD simulation a non-medium increment after GPT labelling prevented partition creation and the principal read. The final health observation survived. The matched clean simulation reached the full read. [Reproducer](reproduce.py) and [observations](reproduction.txt) record this defect as history. They define no future acceptance rule.
- The [independent archive checker](check_archive.py) matched four build formats, including sixteen isolated simulation outcomes. It rejected altered source and payload controls. See [recorded output](check_archive.txt). Repeat at the frozen commit using the instructions in the addendum, from an ordinary account in an isolated environment.

Retain the evidence even if a later version resolves the defect. An operator should be able to tell exactly which revision behaved this way. A separate [candidate workflow](https://github.com/Julesc013/disktest/actions/runs/50456687061) targets the frozen release branch. Its result cannot change the archived source or supply missing reviews.

## Publication and fresh downloads

[Archived prerelease](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.13) · [Post-publication receipt](publication.json) · [Independent review commit](https://github.com/Julesc013/disktest/commit/d0f4bc8edff74c2d1fc79118e8173f6b2d6118e6)

The normal candidate workflow failed. The archive was published manually with a failed-qualification warning. From 08:19:22 to the correction at 08:20:53 UTC the release was classified as Latest despite the pre-release selection shown in the editor. The subsequent GitHub API check returned prerelease true, draft false, and v0.8.5 as latest stable. The tag points to the reviewed commit. All six fresh downloads matched the reviewed bytes and GitHub digests. The archive checker reproduced the recorded output on these downloads. These checks do not close G10 or any other approval.
