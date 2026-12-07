"""Restrictive policy data, provenance-bound classification and routing."""
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

from . import command_output
from . import disk_health
from . import models
from . import runtime_errors


# Embedded routing data is deliberately separate from the fixed command executor.
# These are supplied-document routes, not a current compatibility database.
POLICY_SOURCES = {
    "project": "Project workshop policy: verified Linux/backend geometry; EMC/Sun/3PAR preserve configuration and permit qualified local reads, with specialist acceptance separate; ordinary HP/HPE full read by default, selected or required HDD zeroing through ordinary effect and approval checks",
    "allocation": "Field Services Workshop Allocation, supplied copy, sections 4.2/5.1, pp. 10/11",
    "wiki": "Disk Testing Procedure, supplied internal wiki snapshot; several branches unfinished",
    "emc-training": "Lakrisi Training day EMC, 26 June 2025, pp. 1-2",
    "emc-matrix": "VNX/CLARiiON/Celerra compatibility matrix, 28 February 2020; current revision unverified",
    "vnx1": "EMC Disk Test for EraseIT, supplied Gen1 guide, pp. 1-8",
    "vnx2": "VNX2Gen Disk Test, supplied Gen2 example, pp. 1-4",
    "sun-solaris": "Solaris Disk Testing2, supplied Publisher procedure, rendered pp. 1-7",
    "sun-fc": "Testing SUN FC Drives, supplied FC-AL procedure, pp. 1-21",
}


def _platform(title, station, requirements, sources):
    return {"title": title, "station_hint": station, "requirements": requirements, "sources": sources}


PLATFORMS = {
    "unknown": _platform("Unresolved intended deployment", "Identify the intended system before qualification",
        ["Match physical part/carrier and intended deployment; interface and sector size are insufficient."], ["allocation"]),
    "generic-linux": _platform("Generic directly attached Linux bench", "Audited Linux host with supported direct physical-device access",
        ["The operator must establish that this Linux route fits the intended deployment.",
         "All measured identity, ownership, geometry, health and capability gates remain mandatory."], ["project", "allocation", "wiki"]),
    "dell-poweredge": _platform("Dell PowerEdge server acceptance", "Compatible PowerEdge test server",
        ["Verify part/generation and required vendor diagnostics.",
         "Resolve MD/storage-intended parts against the array policy before selecting a server."], ["wiki", "allocation"]),
    "hp-proliant": _platform("HP/HPE ProLiant acceptance", "Matching ProLiant generation and HP Insight Diagnostics",
        ["Follow the reviewed platform volume/diagnostics lifecycle.",
         "Ordinary HP/HPE HDDs use a full logical read by default. Samples, temporary metadata and selected or required full zeroing need the evaluated policy, work-order checks and fresh effect approval. The read default avoids unnecessary full zeroing; it is not a writing prohibition."], ["wiki", "project"]),
    "hp-3par": _platform("HP/HPE 3PAR acceptance", "Compatible 3PAR system and reviewed specialist procedure",
        ["Preserve appliance-specific layout, protection and security configuration; ordinary HP/HPE server-disk treatment does not establish this route.",
         "The local backend permits diagnostics and a qualified full logical read only; no host writes, firmware-test starts, formatting, discard or removal are authorized by the specialist label."], ["project"]),
    "hpe-unspecified": _platform("Unresolved HP/HPE offering", "Identify server versus storage offering and approved fixture",
        ["An HP/HPE brand alone does not identify ProLiant versus MSA or another offering."], ["allocation", "project"]),
    "ibm-system-x": _platform("IBM System x acceptance", "Compatible x3650 generation and reviewed DSA procedure",
        ["Resolve physical disk-to-controller mapping and per-disk virtual drive ownership before vendor testing."], ["wiki"]),
    "dell-equallogic": _platform("Dell EqualLogic acceptance", "Compatible EqualLogic rack and approved station procedure",
        ["ONE DISK AT A TIME on the station; per-device local locks do not enforce this array resource limit.",
         "Verify the station's actual test and result logic; the referenced script was not supplied."], ["wiki"]),
    "emc-unspecified": _platform("Unresolved Dell EMC family", "Identify the exact array family and compatible fixture",
        ["Match carrier TLA, marketing part, enclosure, platform and current OE compatibility before insertion.",
         "Do not infer test eligibility from unbound status; system disks require independent protection."], ["emc-training", "emc-matrix"]),
    "emc-vnx1": _platform("EMC VNX/CLARiiON Gen1", "Compatible Gen1 array with a reviewed service procedure",
        ["Verify current TLA/marketing part/OE/enclosure compatibility before insertion.",
         "Protect OS disks, including the documented first four VNX disks even if unbound.",
         "Correlate physical part, LUN, completed background verification and interval logs; Gen2 differs."], ["emc-training", "emc-matrix", "vnx1"]),
    "emc-vnx2": _platform("EMC VNX Gen2", "Compatible VNX2 array with a reviewed Gen2 procedure",
        ["Verify minimum OE and exact part/enclosure compatibility before insertion; the supplied matrix is historical.",
         "Protect OS disks and map physical part to temporary RAID group/LUN.",
         "Gen1 bind/cleanup commands are not assumed valid; completed verify still requires log assessment."], ["emc-training", "emc-matrix", "vnx2"]),
    "emc-vnxe": _platform("EMC VNXe acceptance", "Compatible VNXe test system",
        ["The supplied training requires VNXe acceptance; the Gen1 guide excludes VNXe."], ["emc-training", "vnx1"]),
    "emc-unity": _platform("EMC Unity acceptance", "Compatible original Unity array",
        ["Verify exact part, enclosure, drive role and minimum OE.",
         "The supplied wiki lacks a complete acceptance/cleanup sequence; obtain a reviewed procedure."], ["wiki", "emc-matrix"]),
    "emc-unity-xt": _platform("EMC Unity XT acceptance", "Compatible Unity XT array",
        ["Do not assume original Unity compatibility applies to Unity XT.",
         "Obtain current part/OE compatibility and a complete reviewed test/cleanup procedure."], ["wiki", "emc-matrix"]),
    "emc-specialist": _platform("EMC Data Domain / Isilon / other specialist storage", "Storage specialist and exact platform fixture",
        ["Confirm platform-specific compatibility/licensing and reviewed acceptance; VNX/Unity procedures are not substitutes."], ["emc-training"]),
    "ibm-san-v": _platform("IBM Storwize / SAN V", "Matching V3700/V5000/V7000 generation",
        ["Verify code level, part compatibility, quorum/member protection and reviewed certify/array lifecycle."], ["wiki", "allocation"]),
    "ibm-san-ds": _platform("IBM SAN DS", "Compatible DS3524/DS3512 and SANtricity fixture",
        ["Validate media-scan completion and interval events; configuration wiping does not prove full overwrite."], ["wiki", "allocation"]),
    "ibm-fibre": _platform("IBM Fibre DS", "Compatible DS4700/SANtricity fixture",
        ["Array/DAC-store actions need platform ownership beyond a local disk lock."], ["wiki", "allocation"]),
    "sun-solaris": _platform("Sun Solaris server disk", "Compatible Solaris/SUE server and approved handling procedure",
        ["Identify newly inserted disk, actual VTOC/EFI label and required destructive analyze/verify context.",
         "format-menu verify and analyze-menu verify have different meanings; use the reviewed procedure."], ["sun-solaris", "project"]),
    "sun-fc": _platform("Sun FC-AL disk", "Compatible Solaris FC-AL fixture; supplied example uses V490/SUE",
        ["FC transport alone does not establish this route; confirm Sun part and FC-AL topology.",
         "Preserve label/defect baseline, whole-disk verify evidence and safe unconfiguration requirements."], ["sun-fc", "project"]),
    "sun-unspecified": _platform("Unresolved Sun offering", "Identify the applicable Solaris or storage fixture",
        ["A Linux scan does not replace the documented Sun acceptance route."], ["sun-solaris", "sun-fc", "project"]),
    "netapp": _platform("NetApp acceptance", "Storage specialist and compatible NetApp fixture",
        ["The supplied wiki branch is unfinished; obtain an approved complete procedure before execution."], ["wiki", "allocation"]),
    "array-unspecified": _platform("Other or unresolved dedicated storage", "Exact intended storage system and specialist",
        ["Dedicated-storage/SAN purchases require the applicable storage system, not a generic server."], ["allocation"]),
}


POLICY_MAX_BYTES = 128 * 1024


def preservation_platform(identifier):
    """Closed built-in policy; a site-supplied name cannot grant local work."""
    return identifier in PLATFORMS and (
        identifier == "hp-3par" or identifier.startswith(("emc-", "sun-")))


POLICY_MATCH_FIELDS = ("vendor", "model", "serial", "firmware", "protocol", "transport", "media",
                       "brand", "platform", "part_number", "vendor_prefix", "model_prefix")


def policy_object(value, required, optional, label):
    if not isinstance(value, dict):
        raise runtime_errors.CheckError(label + " must be an object")
    keys = set(value)
    missing, unknown = set(required) - keys, keys - set(required) - set(optional)
    if missing or unknown:
        raise runtime_errors.CheckError("%s invalid keys: missing=%s unknown=%s" % (label, sorted(missing), sorted(unknown)))
    return value


def policy_string(value, label, maximum=2000, identifier=False):
    if not isinstance(value, str) or not value or len(value) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise runtime_errors.CheckError(label + " must be nonempty bounded text without control characters")
    if identifier and not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", value):
        raise runtime_errors.CheckError(label + " must be a lowercase identifier (letters, digits, hyphens; <=64 characters)")
    return value


def policy_strings(value, label, maximum=32, identifiers=False):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise runtime_errors.CheckError(label + " must be a nonempty bounded list")
    result = [policy_string(v, label, 2000, identifiers) for v in value]
    if len(set(result)) != len(result):
        raise runtime_errors.CheckError(label + " has duplicate entries")
    return result


def validate_policy_document(document):
    policy_object(document, ("schema_version", "policy_id", "sources", "platforms", "rules"), ("description", "reviewed_generic_parts"), "Policy")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise runtime_errors.CheckError("Unsupported policy schema_version; expected exact integer 1")
    policy_string(document["policy_id"], "policy_id", identifier=True)
    if "description" in document:
        policy_string(document["description"], "description")
    for key, limit in (("sources", 64), ("platforms", 64), ("rules", 256)):
        if not isinstance(document[key], list) or len(document[key]) > limit:
            raise runtime_errors.CheckError("Policy %s must be a list of at most %s entries" % (key, limit))
    sources = set(POLICY_SOURCES)
    cited_site_sources = set()
    for entry in document["sources"]:
        policy_object(entry, ("id", "title", "revision"), ("reference",), "Source")
        sid = policy_string(entry["id"], "Source id", identifier=True)
        if sid in sources:
            raise runtime_errors.CheckError("Duplicate/reserved source id: " + sid)
        sources.add(sid)
        for name in ("title", "revision", "reference"):
            if name in entry:
                policy_string(entry[name], "Source " + name)
        if entry.get("reference"):
            cited_site_sources.add(sid)
    def check_sources(entry, label):
        refs = policy_strings(entry["sources"], label + " sources", identifiers=True)
        if not set(refs) <= sources:
            raise runtime_errors.CheckError(label + " cites unknown source identifiers")
    platforms = set(PLATFORMS)
    for entry in document["platforms"]:
        policy_object(entry, ("id", "title", "station_hint", "requirements", "sources"), (), "Platform")
        pid = policy_string(entry["id"], "Platform id", identifier=True)
        if not pid.startswith("site-") or pid in platforms:
            raise runtime_errors.CheckError("New platforms need a unique site- prefix; built-in routes cannot be replaced")
        platforms.add(pid)
        for name in ("title", "station_hint"):
            policy_string(entry[name], "Platform " + name)
        policy_strings(entry["requirements"], "Platform requirements")
        check_sources(entry, "Platform")
    rules = set()
    for entry in document["rules"]:
        policy_object(entry, ("id", "match", "effect", "reason", "sources"), (), "Rule")
        rid = policy_string(entry["id"], "Rule id", identifier=True)
        if rid in rules:
            raise runtime_errors.CheckError("Duplicate rule id: " + rid)
        rules.add(rid)
        policy_string(entry["reason"], "Rule reason")
        check_sources(entry, "Rule")
        if isinstance(entry["match"], dict) and "context" in entry["match"]:
            raise runtime_errors.CheckError("Policy rule %s uses removed context selection. Review this rule and remove its context condition: company restrictions now apply on every run." % rid)
        policy_object(entry["match"], (), POLICY_MATCH_FIELDS, "Rule match")
        for name, values in entry["match"].items():
            policy_strings(values, "Rule match " + name)
        effect = policy_object(entry["effect"], (),
                               ("max_profile", "route_to", "require_full_write", "require_full_read", "require_self_tests", "forbid_discard", "forbid_remove"), "Rule effect")
        if not effect:
            raise runtime_errors.CheckError("Rule effect cannot be empty")
        if "max_profile" in effect and effect["max_profile"] not in ("inventory", "read", "metadata"):
            raise runtime_errors.CheckError("max_profile may only restrict to inventory, read or metadata")
        if "route_to" in effect and (not isinstance(effect["route_to"], str) or effect["route_to"] not in platforms or effect["route_to"] == "generic-linux"):
            raise runtime_errors.CheckError("route_to must name a known manual route; it cannot enable generic Linux")
        for name in ("require_full_write", "require_full_read", "forbid_discard", "forbid_remove"):
            if name in effect and effect[name] is not True:
                raise runtime_errors.CheckError(name + " is restrictive only and must be true")
        if "require_self_tests" in effect:
            kinds = effect["require_self_tests"]
            if (not isinstance(kinds, list) or not kinds or len(kinds) > 2 or
                    any(kind not in ("short", "long") for kind in kinds) or len(set(kinds)) != len(kinds)):
                raise runtime_errors.CheckError("require_self_tests must contain unique short/long obligations")
    parts = document.get("reviewed_generic_parts", [])
    if not isinstance(parts, list) or len(parts) > 64:
        raise runtime_errors.CheckError("Reviewed generic parts must be a list of at most 64 records")
    identifiers, matches = set(), set()
    for entry in parts:
        policy_object(entry, ("id", "match", "reference", "reason", "sources"), (), "Reviewed generic part")
        identifier = policy_string(entry["id"], "Reviewed generic part id", identifier=True)
        if not identifier.startswith("site-") or identifier in identifiers:
            raise runtime_errors.CheckError("Reviewed generic parts require unique site- identifiers")
        identifiers.add(identifier)
        for name in ("reference", "reason"):
            policy_string(entry[name], "Reviewed generic part " + name)
        refs = policy_strings(entry["sources"], "Reviewed generic part sources", identifiers=True)
        if not set(refs) <= cited_site_sources:
            raise runtime_errors.CheckError("Reviewed generic parts require independently cited site source records with references")
        match = entry["match"]
        policy_object(match, GENERIC_PART_FIELDS, (), "Reviewed generic part exact match")
        for name in GENERIC_PART_TEXT_FIELDS:
            policy_string(match[name], "Reviewed generic part " + name)
        if match["protocol"] not in ("ata", "scsi", "nvme") or match["media"] not in ("hdd", "ssd"):
            raise runtime_errors.CheckError("Reviewed generic part needs a known native protocol and media")
        for name in ("logical", "physical", "size"):
            if type(match[name]) is not int or not 0 < match[name] <= 2**63-1:
                raise runtime_errors.CheckError("Reviewed generic part needs exact positive bounded byte geometry")
        if (not disk_health.conventional_block_length(match["logical"]) or
                match["physical"] < match["logical"] or match["physical"] % match["logical"] or
                match["size"] % match["logical"]):
            raise runtime_errors.CheckError("Reviewed generic part geometry is not an ordinary aligned data exposure")
        if type(match["protection_type"]) is not int or match["protection_type"] not in (0, 1, 2, 3):
            raise runtime_errors.CheckError("Reviewed generic part needs an exact known protection type")
        identity = tuple(match[name] for name in GENERIC_PART_FIELDS)
        if identity in matches:
            raise runtime_errors.CheckError("Duplicate exact reviewed generic part match")
        matches.add(identity)
    return document


def read_policy_file(filename):
    """Read one immutable, bounded snapshot via no-follow directory descriptors.

    Privileged runs require root-owned files and ancestors. A root-owned sticky
    temporary parent is allowed, but the contained policy directory/file must
    still be owned by the effective user/root and not group/world writable.
    """
    if not sys.platform.startswith("linux"):
        raise runtime_errors.CheckError("Policy trust checks require Linux")
    absolute = os.path.abspath(filename)
    parts = Path(absolute).parts[1:]
    if not parts:
        raise runtime_errors.CheckError("Policy path must name a regular file")
    allowed_owners = {0} if os.geteuid() == 0 else {0, os.geteuid()}
    def trusted(st, directory):
        if st.st_uid not in allowed_owners:
            raise runtime_errors.CheckError("Policy path ownership is not trusted for this effective user")
        writable = st.st_mode & 0o022
        sticky_root = directory and st.st_uid == 0 and st.st_mode & stat.S_ISVTX
        if writable and not sticky_root:
            raise runtime_errors.CheckError("Policy file/ancestor is group/world writable")
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    fd = None
    try:
        trusted(os.fstat(directory), True)
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
            try:
                trusted(os.fstat(child), True)
            except BaseException:
                os.close(child)
                raise
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=directory)
        before = os.fstat(fd)
        trusted(before, False)
        if not stat.S_ISREG(before.st_mode) or before.st_size > POLICY_MAX_BYTES:
            raise runtime_errors.CheckError("Policy must be a regular file of at most 128KiB")
        chunks = []
        total = 0
        while total <= POLICY_MAX_BYTES:
            chunk = os.read(fd, min(16384, POLICY_MAX_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        after = os.fstat(fd)
        if total > POLICY_MAX_BYTES or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise runtime_errors.CheckError("Policy changed while reading or exceeded 128KiB; no device command authorized")
        raw = b"".join(chunks)
        try:
            text = raw.decode("utf-8", "strict")
        except UnicodeError as exc:
            raise runtime_errors.CheckError("Policy must be UTF-8 JSON: " + str(exc))
        document = command_output.parse_json(models.CommandResult(["policy-file", absolute], 0, text))
        validate_policy_document(document)
        return document, hashlib.sha256(raw).hexdigest(), absolute
    except OSError as exc:
        raise runtime_errors.CheckError("Cannot securely read policy file: " + str(exc))
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


def platform_catalog(config):
    result = dict(PLATFORMS)
    for item in config.policy_data.get("platforms", []):
        result[item["id"]] = item
    return result


def rule_matches(rule, device, config):
    for name, values in rule["match"].items():
        attribute = name[:-7] if name.endswith("_prefix") else name
        actual = getattr(config, attribute) if attribute in ("brand", "platform", "part_number") else getattr(device, attribute)
        observations = [actual]
        if attribute in ("model", "vendor") and device.kernel_identity.get(attribute):
            observations.append(device.kernel_identity[attribute])
        if name.endswith("_prefix"):
            if not any(observed.startswith(value) for observed in observations for value in values):
                return False
        elif not any(observed in values for observed in observations):
            return False
    return True


def recorded_system_route(value, catalog):
    """Exact recorded names only; unfamiliar text never grants local testing."""
    def normalize(text):
        return " ".join(re.sub(r"[-_]", " ", text).casefold().split())
    names = {}
    def register(label, pid):
        names.setdefault(normalize(label), set()).add(pid)
    for pid, entry in catalog.items():
        register(pid, pid)
        register(entry["title"], pid)
        if entry["title"].endswith(" acceptance"):
            register(entry["title"][:-len(" acceptance")], pid)
    for label, pid in (("HP ProLiant", "hp-proliant"), ("HPE ProLiant", "hp-proliant"),
                       ("HP 3PAR", "hp-3par"), ("HPE 3PAR", "hp-3par"), ("3PAR", "hp-3par"),
                       ("EMC VNX1", "emc-vnx1"), ("EMC VNX2", "emc-vnx2"),
                       ("Sun Solaris", "sun-solaris"), ("Sun FC-AL", "sun-fc")):
        register(label, pid)
    matches = names.get(normalize(value), set())
    return next(iter(matches)) if len(matches) == 1 else None


GENERIC_PART_TEXT_FIELDS = ("part_number", "vendor", "model", "firmware", "protocol", "media")
GENERIC_PART_FIELDS = GENERIC_PART_TEXT_FIELDS + ("logical", "physical", "size", "protection_type")
SPECIALIST_FLAGS = frozenset(("emc", "sun", "3par"))


def generic_part_candidates(device, config):
    """Exact site-reviewed equivalence only; a match is not an approval.

    Never use a global brand exception. The current native/physical facts,
    work-order part and policy snapshot must independently match. Explicit
    specialist intended-system routing is never removable here.
    """
    if (not config.audited or not device.unique_id() or not device.diskseq or
            not config._target_session_id or not config.part_number or not config.order_ref or
            not re.fullmatch(r"[a-f0-9]{64}", config.policy_digest) or
            config.platform != "generic-linux" or
            (config.target_system.strip() and recorded_system_route(config.target_system, platform_catalog(config)) != "generic-linux") or
            not disk_health.brand_flags(device, config.brand) & SPECIALIST_FLAGS or
            disk_health.block_geometry_reason(device) or device.peripheral != "disk"):
        return ()
    actual = {"part_number": config.part_number, "vendor": device.vendor, "model": device.model,
              "firmware": device.firmware, "protocol": device.protocol, "media": device.media,
              "logical": device.logical, "physical": device.physical, "size": device.size,
              "protection_type": device.protection.get("type")}
    matches = []
    for record in config.policy_data.get("reviewed_generic_parts", ()):
        if not isinstance(record, dict) or not isinstance(record.get("match"), dict):
            continue
        proposed = record["match"]
        if (set(proposed) == set(actual) and all(type(actual[name]) is type(proposed[name]) and
                                                actual[name] == proposed[name] for name in actual)):
            matches.append(record)
    # Ambiguity never becomes generic classification.
    return tuple(matches) if len(matches) == 1 else ()


def generic_part_review(device, config, record):
    """An ephemeral attribution of a site classification record, not effect authority."""
    material = {"epoch": config._target_session_id, "device": device.identity(),
        "path": device.path, "vendor": device.vendor, "firmware": device.firmware,
        "media": device.media, "protocol": device.protocol, "transport": device.transport,
        "kernel_identity": device.kernel_identity, "geometry": device.block_geometry,
        "native_capacity": device.native_capacity, "part": config.part_number,
        "order": config.order_ref, "declared_brand": config.brand, "platform": config.platform,
        "destination": config.target_system, "policy_sha256": config.policy_digest,
        "policy_snapshot": config.policy_data, "record": record}
    binding = hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()
    return {"record_id": record["id"], "reference": record["reference"],
            "binding": binding, "target_epoch": config._target_session_id}


def reviewed_generic_part(device, config):
    candidates = generic_part_candidates(device, config)
    if not candidates:
        return None
    expected = generic_part_review(device, config, candidates[0])
    return candidates[0] if config._classification_review == expected else None


def effective_brand_flags(device, config):
    flags = disk_health.brand_flags(device, config.brand)
    return flags - SPECIALIST_FLAGS if reviewed_generic_part(device, config) else flags


def routing_decision(device, config):
    catalog = platform_catalog(config)
    if config.platform not in catalog:
        raise runtime_errors.CheckError("Unknown intended-system id %r; use --list-systems or an explicit validated policy file" % config.platform)
    reasons, manual_routes, matches, local_blocks = [], [], [], []
    intended_system_gaps = []
    transfer_required = False
    preservation_read = False
    caps = []
    full_write = config.full_write_required == "yes"
    forbid_discard = forbid_remove = False
    if config.platform != "generic-linux":
        manual_routes.append(config.platform)
        gap = "Intended-system acceptance (%s) remains a separate requirement; authorized local Linux evidence does not establish that acceptance" % catalog[config.platform]["title"]
        reasons.append(gap)
        intended_system_gaps.append(gap)
        if config.platform == "unknown":
            local_blocks.append("The intended deployment is unresolved; confirm the required environment before testing")
        elif preservation_platform(config.platform):
            preservation_read = transfer_required = True
        elif config.platform not in ("dell-poweredge", "hp-proliant", "ibm-system-x"):
            local_blocks.append("The recorded dedicated storage/specialist platform requires its approved test environment: " + catalog[config.platform]["title"])
            transfer_required = True
    if config.target_system.strip():
        recorded = recorded_system_route(config.target_system, catalog)
        if recorded is None:
            manual_routes.append("unknown")
            gap = "The recorded target system %r has no classified acceptance route; confirm its required environment before deployment" % config.target_system
            reasons.append(gap)
            intended_system_gaps.append(gap)
        elif recorded != "generic-linux":
            manual_routes.append(recorded)
            gap = "The recorded target system requires " + catalog[recorded]["title"]
            reasons.append(gap)
            intended_system_gaps.append(gap)
            if recorded == "unknown":
                local_blocks.append("The recorded target system is unresolved; confirm the required environment before testing")
            elif preservation_platform(recorded):
                preservation_read = transfer_required = True
            elif recorded not in ("dell-poweredge", "hp-proliant", "ibm-system-x"):
                local_blocks.append("The recorded dedicated storage/specialist system has no authorized local active-test route: " + catalog[recorded]["title"])
                transfer_required = True
    if config.part_match == "no" or config.system_match == "no":
        local_blocks.append("Operator reported a part or intended-system mismatch; resolve with the responsible workshop/Logistics owner")
    if config.order_reviewed == "no":
        local_blocks.append("The work order/additional instructions have not been reviewed; complete that check before testing")
    # Missing human confirmation is a pending start gate, not another procedure.
    # In particular it must not turn a destructive preview into an information
    # plan which would later change after the operator answers yes.
    flags = effective_brand_flags(device, config)
    for rule in config.policy_data.get("rules", []):
        if not rule_matches(rule, device, config):
            continue
        matches.append(rule)
        effect = rule["effect"]
        if "route_to" in effect:
            manual_routes.append(effect["route_to"])
            local_blocks.append("Policy %s requires manual route %s: %s" % (rule["id"], effect["route_to"], rule["reason"]))
            if effect["route_to"] != "unknown":
                transfer_required = True
        if "max_profile" in effect:
            caps.append(effect["max_profile"])
        full_write = full_write or effect.get("require_full_write", False)
        forbid_discard = forbid_discard or effect.get("forbid_discard", False)
        forbid_remove = forbid_remove or effect.get("forbid_remove", False)
    if "emc" in flags and not any(pid.startswith("emc-") for pid in manual_routes):
        manual_routes.append("emc-unspecified")
    if "sun" in flags and not any(pid.startswith("sun-") for pid in manual_routes):
        manual_routes.append("sun-unspecified")
    if "3par" in flags and "hp-3par" not in manual_routes:
        manual_routes.append("hp-3par")
    if flags & {"emc", "sun", "3par"}:
        preservation_read = transfer_required = True
    if disk_health.block_geometry_reason(device):
        local_blocks.append(disk_health.block_geometry_reason(device))
    if manual_routes:
        reasons.append("Manual handoff is informational only: no SSH connection, remote program or array mutation will be executed")
    return {"reasons": list(dict.fromkeys(reasons)), "local_block_reasons": list(dict.fromkeys(local_blocks)), "routes": list(dict.fromkeys(manual_routes)),
            "matches": matches, "caps": caps, "full_write": full_write,
            "forbid_discard": forbid_discard, "forbid_remove": forbid_remove,
            "transfer_required": transfer_required, "preservation_read": preservation_read,
            "intended_system_gaps": tuple(dict.fromkeys(intended_system_gaps))}
