from pathlib import Path
import runpy
admission = runpy.run_path(str(Path(__file__).resolve().parents[1]/"admission.py"))["admission"]
acquire = "THOR MODEM ARC V187: state=held prior_ack=0x1 write_attempt=0x6 satisfied=0x7 cx=9 mss=7 xo=3 modem_min=6/7/3"
blocked = "THOR PAS4 PROBE: methods=1 fresh_stop=1 routes=1 rails=0 provider_absent=1"
admitted = blocked.replace("rails=0", "rails=1")
def assess(version, *messages):
    return admission(list(enumerate(messages)), version)["gate"]
def rejects(version, *messages):
    try:
        assess(version, *messages)
    except ValueError:
        return
    raise AssertionError(messages)
assert assess(224, acquire, blocked)["missing"] == ["rails"]
assert assess(225, acquire, admitted+" held_mask=0x7")["status"] == "admitted"
for mask in range(7):
    assert assess(225, acquire, blocked+" held_mask="+(hex(mask) if mask else "0"))["held_mask"] == mask
assert assess(225, acquire) is None
for scenario in [(224, acquire, admitted+" held_mask=0x7"), (225, acquire, admitted),
                 (225, acquire, blocked+" held_mask=0x7"), (225, acquire, admitted+" held_mask=0"),
                 (225, acquire, blocked+" held_mask=0x8"), (225, admitted+" held_mask=0x7"),
                 (224, acquire, blocked, blocked), (224, blocked, acquire),
                 (224, acquire.replace("0x6", "0x7"), blocked),
                 (224, acquire.replace("cx=9", "cx=5"), blocked)]:
    rejects(*scenario)
print("PAS4 gate reports acknowledged, held, missing, contradictory, out-of-order, and absent data correctly")
