"""Shared geometry fixtures. Test cases own the expected outcomes."""
from disktest import constants
from disktest import models


def fixture(media="hdd", logical=512):
    return models.Device("/dev/FIXTURE", model="SYNTHETIC", serial="ONLY-TEST",
        wwn="synthetic-identity", major_minor="8:240", diskseq="42",
        protocol="ata", transport="sata", media=media, rpm=7200 if media == "hdd" else 0,
        logical=logical, physical=max(4096, logical), size=4 * constants.GIB + logical,
        selftest_supported=True, health={"passed": True, "temperature": 30})
