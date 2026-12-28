"""Current operator views from real foreground terminal groups on private images."""
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from assemble_validation import require


CASES = (("sas","read",80,50),("sat","read",120,50),("sas","write",80,25),
         ("sat","write",43,50),("sas","verify",160,80),("sat","verify",40,25),
         ("sas","read",60,24),("sat","write",100,24))


def check_gallery(rows):
    require(type(rows) is list and len(rows)==len(CASES),"Incomplete operator gallery")
    for row,(transport,step,width,height) in zip(rows,CASES):
        require(type(row) is dict and set(row)=={"transport","step","width","height","screen","report"}
                and (row["transport"],row["step"],row["width"],row["height"])==(transport,step,width,height)
                and type(row["width"]) is int and type(row["height"]) is int and all(type(row[k]) is str and
                    re.fullmatch("[0-9a-f]{64}",row[k]) for k in ("screen","report")),
                "Invalid operator gallery receipt")
    for key in ("screen","report"):
        require(len({row[key] for row in rows})==len(rows),"Reused operator "+key)


def verify_gallery(material):
    """Repeat the screen checks at assembly. Retain only digests for distribution."""
    require(type(material) is list and len(material)==len(CASES),"Missing operator screens")
    rows = []
    for row,(transport,step,width,height) in zip(material,CASES):
        require(type(row) is dict and type(row.get("screen")) is str,"Missing terminal text")
        text = " ".join(row["screen"].split()).lower()
        before = 0
        for label in ("drive selection","select drive",transport,"quality order","brand on order",
                      "test plan","long step "+step,"approval required","destructive","start or change",
                      "apply","start or change","approved revision 1","paused","controls","paused",
                      "controls","paused","controls","resume ok","final health",
                      "assessment","result pass","review action"):
            at = text.find(label,before)
            require(at>=before,"Missing "+label+" on "+transport+" "+step)
            before = at+len(label)
        require(text.count("approved revision ")==1 and text.count("result pass")==1
                and "result fail" not in text and "result no grade" not in text,"Contradictory screen")
        rows.append(dict(row,screen=sha256(row["screen"].encode()).hexdigest()))
    check_gallery(rows)
    return rows


def _plain(data):
    return re.sub(r"\x1b\[[?0-9;]*[A-Za-z]","",data.decode()).replace("\r","")


def _first_interrupt(t):
    # An echoed interrupt can split a single field across two writes.
    # The narrowest screen wraps the approval number to its own line.
    t.expect(b"Approved")
    tail = _plain(t.expect(b"\n")).strip()
    if tail == "revision":
        tail += " " + _plain(t.expect(b"\n")).strip()
    require(tail == "revision 1", "Expected the first complete approval")
    t.send(b"\x03")


def capture(root):
    """Record the operator's own interaction, with fictional station data only."""
    import sys
    sys.path.insert(0,str(root))
    from tests.engine.test_held_terminals import prepare, terminal, verify

    rows = []
    for slot,(transport,step,width,height) in enumerate(CASES):
        with TemporaryDirectory() as base,terminal(base,slot,transport,long_step=step) as t:
            t.resize(width,height)
            output = []
            expect = t.expect
            def record(prompt):
                data = expect(prompt)
                output.append(data+prompt)
                return data
            t.expect = record
            prepare(t)
            t.send(b"yes\n")
            _first_interrupt(t)
            t.expect(b"Resume")
            t.send(b"\x03")
            t.expect(b"Resume")
            t.send(b"d\n")
            t.expect(b"Resume")
            t.send(b"r\n")
            t.expect(b"Review action")
            t.send(b"exit\n")
            t.wait_for_exit()
            verify(Path(base),0)
            report, = (Path(base)/"reports").glob("*.report.txt")
            text = _plain(b"".join(output))
            rows.append(dict(transport=transport,step=step,width=width,height=height,screen=text,
                             report=sha256(report.read_bytes()).hexdigest()))
    return rows
