# DiskTest field evaluation and stable integration review

9 December 2026 (AEDT). Field candidate: [v0.9.0-rc.6](https://github.com/Julesc013/disktest/releases/tag/v0.9.0-rc.6), source `5ae4c4f2290a333af066dacf7b028a1c1580580e`. Start field evaluation with one positively identified expendable drive. The narrow repository and publication-tool repairs from this review do not require new workshop runtime bytes.

## Candidate history

| Compared with its predecessor | Commits ahead | Principal operator or engineering change |
| --- | ---: | --- |
| [0.8.5 baseline](https://github.com/Julesc013/disktest/releases/tag/v0.8.5) | — | Single-file runtime, scoped continuation decision, Result/Why/Next, interrupt controls, settings recovery and ordinary HP/HPE full-read default. |
| [RC1](https://github.com/Julesc013/disktest/compare/v0.8.5...v0.9.0-rc.1) | 55 | Preserve mixed failure causes, original observation identity, bounded recovery and worker ownership. Fresh review/approval, opt-in qualification JSON and transactional installation. |
| [RC2](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.1...v0.9.0-rc.2) | 30 | Put available choices before shorter prompts, consolidate summary warnings, keep Enter/Back semantics and explicitly migrate valid RC1 settings. |
| [RC3](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.2...v0.9.0-rc.3) | 52 | Journal before target selection, one invocation across drive changes, independent display/file levels, schema migration, typed operation snapshots, incremental fio parsing, four-format delivery. |
| [RC4](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.3...v0.9.0-rc.4) | 11 | Decompose the former 16,509-line engine, normalize commands, check selected options before discovery, share dispatch across formats, index completion evidence and widen Linux userspace testing. |
| [RC5](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.4...v0.9.0-rc.5) | 124 | Integrate media and specialist scope, preserve-data selection, observed capabilities, automatic/preferred/strict read backends, explicit worker settlement, journal segments and verified delivery. |
| [RC6](https://github.com/Julesc013/disktest/compare/v0.9.0-rc.5...v0.9.0-rc.6) | 11 | Carry forward the RC5 drive procedure. Repair successor settings readers, version-bound qualification, builder collision checks, permanent administrator lifecycle evidence and fresh public-download verification. |

Each adjacent comparison had zero commits behind. The API returned a capped 300-file listing for each release interval. Commit counts describe ancestry and do not measure functional completeness. See the [RC5 closeout](rc5/RC5-CLOSEOUT-20261208.md), [RC6 review](rc6/REVIEW-20261209.md) and [final publication receipt](rc6/receipts/publication-5ae4c4f/README.md).

## Independent software spot checks

The review reconstructed the tagged launcher and 54 package modules and matched each file to its Git blob SHA. The source launcher reported 0.9.0-rc.6. All 44 catalog entries ran with the simulated backend, job acknowledgement and permitted simulated destructive scope. Additional runs exercised SSD plan-only, missing work-order acknowledgement, missing destructive approval and explicitly selected discard failure. Simulated flags are test harness inputs.

| Synthetic observation | Actual result |
| --- | --- |
| Ordinary HDD, SSD, HPE HDD/SSD, NVMe 4Kn | PASS within respective simulated scope |
| EMC 520 and Sun specialist | Both exit 4. EMC needed a compatible system. Sun completed its local read and retained specialist acceptance. |
| Medium error, identity change, CRC, failed flush, interrupted read | Failure 2, unsafe stop 2, HOLD 3, HOLD 3, interruption 130 respectively |
| Optional discard fault | With discard off, required work passed. Selecting discard exercised the rejected ioctl and produced incomplete qualification. |
| HDD 1,024/2,048-byte logical sectors | Both simulated full zeros completed. A site permitting only 512/4,096 must restrict its physical trials accordingly. |
| Hot HDD/SSD | Observation-only defaults allowed both synthetic procedures to pass. Bench reviewers must establish applicable thermal limits before work. |

The execution loop revalidates the approved plan before each step, records incomplete dependencies and checks exact partition identity after a skipped mutating worker settles. A conditional extended self-test can run after incomplete host coverage. Missing required host evidence remains visible in the result. Code review sampled the tagged engine, admission, execution, result and settings modules. End-to-end synthetic behavior and requirement associations cannot establish every branch or physical effect.

## Repository findings

- The historical release verifier permits a later README-only main. The live comparison against its recorded baseline also contains the agent instructions added after publication. A development verifier regression now exercises that exact reviewed blob with the README and rejects a changed blob, renamed path or additional runtime change. The historical verifier retains its original timing and scope.
- The stable acceptance document still described older settings readers and open items from an earlier snapshot. Its current text directs reviewers to the RC6 mappings, RC5 procedure decisions and RC6 implementation review. Delivered stable and 1.0 migrations still require rehearsal.
- The main and development homepages now start with a checksum-verified simulation, show what can erase data, then explain a real session, results and alternative installation routes. Main uses pinned guide links and development uses repository-relative guides.
- Issue 3 is a closed 0.8.3 bench task. Use the current acceptance protocol. Issue 4 remains useful for reproduced parsing, custody, coverage, resource or usability findings. Issue 5 concerns authentic missing originals. Issue 6 awaits the maintainer's license decision. Closed PR 11 describes RC2. Before eventual integration, use one current draft tracker and reconcile both branch READMEs and agent instructions.

## Stable decision

1. Identify the bench, controller/firmware, kernel, tools, authorized effects, exact candidate asset and test media. Begin with a single approved drive and store Debug logs on separate backing. Record plans, warnings, interventions, final disposition and actual ending state.
2. Cover required drive types and geometries, preservation and specialist cases, real interruptions, independent targets and deployment paths. Use the [19-case physical template](../PHYSICAL_QUALIFICATION_TEMPLATE.json). Record reasons for blocked or inapplicable cells.
3. Run the unassisted operator pilot. Review target choice, scope comprehension, approval, controls and interpretation. Escalate any wrong-target approval, unapproved operation, duplicate mutation or false PASS immediately.
4. Turn a demonstrated defect into a redacted fixture, targeted regression, fix and affected reruns. Publish a successor candidate when changed runtime or field-facing delivery needs testing. Measure long-run RSS, log growth, CPU and throughput before optimizing.
5. Reconcile the integration branches and freeze CLI, settings, report/event schemas, effects, coverage, approval and installation ownership. Run distinct stable and 1.0 migration/build rehearsals, finish the company/design/physical/operator G11 record, qualify the exact stable source and verify public downloads after publication.
6. Evaluate 1.0 from the accepted scope. Verify the change of the unset log default from Debug to Verbose and preservation of explicit choices, all packaging routes, upgrade, rollback and fresh approval. See the [stable acceptance protocol](STABLE-ACCEPTANCE.md).

The 35 focused specialist, stable-recovery and verifier tests passed locally after adding the packaging fixture inputs. Hosted release metrics belong to their original recorded executions. This review neither rebuilt the complete historical release bundle nor measured any physical device.
