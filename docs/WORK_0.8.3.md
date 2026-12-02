# DiskTest 0.8.3 implementation and release record

## Authorized objective

Prepare the most complete reviewable Workshop/Lab software release possible from
the verified 0.8.2 source, then merge `dev` into `main` and publish 0.8.3. Preserve
the ordinary procedure and its evidence, identity, ownership and approval gates.
The starting development commit is
`e35012595cf6affc14c8d9dd4d7b399e43544d49`; the published 0.8.2 merge is
`ba83a3f02d675a91ae70c924e17ccf1cc8ea7f6e`.

## Work packages

| Area | Planned deliverable | Acceptance evidence |
| --- | --- | --- |
| Interface | Coherent settings/submenus, concise repeated review, useful emphasis and wrapping | Actual PTY journeys and rendered captures across representative sizes, HDD/SSD and terminal modes |
| Runtime | Smaller responsibilities, immutable command provenance and targeted supervision/evidence hardening | Existing regression suite plus focused fault and property tests |
| Qualification | Explicit software evidence mapping for all 19 physical cases and 190 checks | Source-bound per-test receipts and an independently validated coverage matrix |
| Host readiness | Human and machine-readable environment report without opening a target | Controlled tool-query and invalid-input tests |
| Delivery | Strong receipt validation, clean reproducible package and current operator/developer documentation | Multiple Python versions, native regular-file checks, extracted-package verification and published checksums |

Changes are checkpointed in scoped commits on `dev`. This is a work record, not
a test receipt. The final release notes and `VALIDATION.json` identify what
actually ran against the released source.

## Evidence boundaries

Simulation exercises software decisions using supplied observations. Disposable
regular files exercise real utility behavior on files. Neither supplies physical
device-label identity, controller/firmware behavior, actual cache persistence,
end-to-end protection tags, encryption state, foreign-host reservation, or company
acceptance. The physical qualification record remains pending until those
observations are made on authorized workshop equipment.

Unknown or unsupported native effects remain closed. A missing authentic
historical source archive is not reconstructed and published as an old release.
No licence or company acceptance policy is invented on behalf of its owner.

## Release gate

- Review the actual rendered terminal captures, including narrow/plain output.
- Run the full unchanged-source suite, synthetic CLI matrix and native file checks.
- Validate qualification mappings against exact successful test IDs.
- Verify documentation links, manifests, package contents and receipt bindings.
- Merge the reviewed development revision, validate the merge commit, and publish
  an immutable `v0.8.3` release with the labelled Python ZIP and validation assets.
- Record the remaining physical or owner decisions in the workshop handoff.
