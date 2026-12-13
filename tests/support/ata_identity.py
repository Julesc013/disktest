"""Shared ata identity fixtures. Test cases own the expected outcomes."""


SEAGATE_MODEL = "ST16000NM002J-2TW133"

MICRON_MODEL = "Micron_5200_MTFDDAK3T8TDC_SED"

def ata_translation(fixture, model=SEAGATE_MODEL, solid_state=False):
    fixture.nodes[0].update(model=model[:16], serial="SYNTHETIC-051-A", tran="sas",
                            vendor="ATA", rota=not solid_state)
    fixture.smart.update(model_name=model, serial_number="SYNTHETIC-051-A", vendor="ATA",
                         rotation_rate=0 if solid_state else 7200)
    fixture.smart["device"] = {"protocol": "ATA", "type": "sat"}
