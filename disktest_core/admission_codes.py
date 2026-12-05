"""Scoped finding contracts chosen by the producers of observed facts."""
from . import models
from . import operation_catalog

ACTIVE = operation_catalog.ACTIVE_OPERATIONS
MUTATING = operation_catalog.MUTATING_OPERATIONS
HEALTH_EFFECTS = MUTATING + ("short", "long")

# Each typed code owns its effect scope. Message wording is presentation.
SCOPES = {
    "N-MEDIA": ("classification", (), False),
    "H-MEDIA": ("classification", MUTATING, False),
    "H-SELFTEST-CAPABILITY": ("capability", ("short", "long"), False),
    "H-HEALTH-EVIDENCE": ("required-evidence", HEALTH_EFFECTS, False),
    "H-DEVICE-HEALTH": ("device-health", HEALTH_EFFECTS, False),
    "H-IDLE": ("current-activity", ACTIVE, True),
    "H-SECURITY-EVIDENCE": ("security", MUTATING, False),
    "H-SECURITY-LOCKED": ("security", ACTIVE, True),
    "H-DIAGNOSTIC-COMMAND": ("required-evidence", ACTIVE, True),
    "H-DIAGNOSTIC-WARNING": ("required-evidence", ACTIVE, True),
}


def finding(code, message, source="observed"):
    category, operations, hard = SCOPES[code]
    return models.AdmissionFinding(code, category, str(message), operations, hard, False, source)


def add(device, code, message, source="observed"):
    device.admission_findings.append(finding(code, message, source))
