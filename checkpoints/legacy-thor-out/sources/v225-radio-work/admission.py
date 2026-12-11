"""Decode the PAS4 gate independently of the subsequent baseband exchange."""
import re

number = r"(0x[0-9a-f]+|0)"
rails = re.compile(
    rf"THOR MODEM ARC V187: state=held prior_ack={number} write_attempt={number} "
    rf"satisfied={number} cx=(\d+) mss=(\d+) xo=(\d+) modem_min=(\d+)/(\d+)/(\d+)"
)
gate = re.compile(
    r"THOR PAS4 PROBE: methods=([01]) fresh_stop=([01]) routes=([01]) rails=([01]) "
    rf"provider_absent=([01])(?: held_mask={number})?"
)
names = ("methods", "fresh_stop", "routes", "rails", "provider_absent")

def admission(lines, release):
    acquired = None
    decision = None
    for at, msg in lines:
        if msg.startswith("THOR MODEM ARC V187: state=held"):
            match = rails.fullmatch(msg)
            if acquired is not None or match is None or decision is not None:
                raise ValueError("duplicate, late, or malformed modem ARC acquisition")
            inherited, sent, satisfied, *levels = [int(v, 0) for v in match.groups()]
            if satisfied != 7 or inherited | sent != 7 or inherited & sent:
                raise ValueError("inconsistent modem ARC acknowledgements")
            if any(v < minimum or minimum <= 0 or v > 15
                   for v, minimum in zip(levels[:3], levels[3:])):
                raise ValueError("insufficient or out-of-range acquired ARC floor")
            acquired = dict(at_us=at, prior=inherited, sent=sent, satisfied=satisfied,
                            level=dict(zip(("cx", "mss", "xo"), levels[:3])))
        if not msg.startswith("THOR PAS4 PROBE: methods="):
            continue
        match = gate.fullmatch(msg)
        if decision is not None or match is None:
            raise ValueError("duplicate or malformed PAS4 admission decision")
        checks = {name: value == "1" for name, value in zip(names, match.groups()[:5])}
        mask_text = match.group(6)
        if (release >= 225) != (mask_text is not None):
            raise ValueError("wrong release for retained modem rail mask")
        mask = None if mask_text is None else int(mask_text, 0)
        if mask is not None and (mask > 7 or checks["rails"] != (mask == 7)):
            raise ValueError("PAS4 retained mask contradicts rail prerequisite")
        if checks["rails"] and (acquired is None or acquired["at_us"] > at):
            raise ValueError("modem rails admitted without prior acknowledged acquisition")
        decision = dict(at_us=at, checks=checks, held_mask=mask,
                        status="admitted" if all(checks.values()) else "blocked",
                        missing=[name for name in names if not checks[name]])
    return dict(acquisition=acquired, gate=decision)
