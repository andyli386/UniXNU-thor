#!/usr/bin/env python3
"""Align Settings navigation with actual touch and framebuffer receipts for one captured boot."""
import argparse
from bisect import bisect_left, bisect_right
import json
from pathlib import Path
import re
import runpy
import statistics
import uuid

TOOLS = Path(__file__).resolve().parent.parent
CAPTURE = runpy.run_path(str(TOOLS / "v204-freeze-repair-final/verify-captured-trial.py"))
fields = CAPTURE["fields"]
read_console = runpy.run_path(str(Path(__file__).with_name("console-clock.py")))["console"]


def summarize(values):
    if not values:
        return None
    return {"n": len(values), "min": min(values), "median": statistics.median(values), "max": max(values)}


def parse(lines):
    snapshots, writes, touches, nav = {}, {}, {}, {}
    for _, line in lines:
        f = fields(line)
        if line.startswith("THOR SCANOUT ") and f.get("state") in ("sampled", "no-new-write"):
            snapshots[int(f["at_us"])] = int(f["written"])
        if line.startswith("PONG TOUCH FRAME: "):
            writes[int(f["swap"])] = tuple(int(f[k]) for k in ("enqueue_us", "ready_us", "start_us", "done_us"))
        settings = re.match(r"PONG SETTINGS\[(\d+)\]: Pong Settings: ", line)
        if not settings:
            continue
        pid = int(settings[1])
        if line[settings.end():].startswith("nav touch="):
            touches[pid, int(f["touch"])] = (int(f["push_us"]), int(f["ui_touch_us"]), int(f["recv_us"]))
        if re.match(r"Trace nav\d+ ", line[settings.end():]) and f["result"] in ("finished", "cancelled"):
            start, native, end = (int(f[x]) for x in ("start_us", "native_end_us", "transition_end_us"))
            if start <= native <= end and end > start:
                nav[pid, int(f["id"])] = (start, native, end, f["op"], f["result"])
    points = sorted(snapshots.items())
    if any(a[1] > b[1] for a,b in zip(points, points[1:])):
        raise ValueError("non-monotonic framebuffer counter inside selected boot")
    return points, writes, touches, nav


def analyze(lines):
    points, writes, touches, navigations = parse(lines)
    times = [p[0] for p in points]
    events = []
    for (pid, identity),(start,native,end,op,result) in sorted(navigations.items(), key=lambda item:item[1][0]):
        event = dict(pid=pid, id=identity, op=op, result=result, start_us=start, native_end_us=native,
                     transition_end_us=end, native_us=native-start, total_us=end-start)
        if op == "push":
            # These two wrappers chain the very same native push. Fail closed on adjacent ambiguous events.
            matches = [(idx,t,ui,recv) for (p,idx),(t,ui,recv) in touches.items() if p==pid and 0<=start-t<=1000]
            if len(matches)==1:
                idx,t,ui,recv=matches[0]
                event.update(touch_sequence=idx,receive_to_push_us=t-recv)
                if 0 < ui <= recv:
                    event["touch_timestamp_to_receive_us"]=recv-ui
        contained = [w for w in writes.values() if start<=w[3]<=end]
        event.update(sampled_completions=len(contained), sampled_ready_to_start_us=summarize([w[2]-w[1] for w in contained]),
                     sampled_copy_us=summarize([w[3]-w[2] for w in contained]))
        inner_l, inner_r=bisect_left(times,start),bisect_right(times,end)-1
        floor = len(contained)
        if inner_l < inner_r:
            floor = max(floor,points[inner_r][1]-points[inner_l][1])
        event["written_lower_bound"]=floor
        outer_l,outer_r=bisect_right(times,start)-1,bisect_left(times,end)
        if outer_l>=0 and outer_r<len(times):
            upper=points[outer_r][1]-points[outer_l][1]
            if upper < floor:
                raise ValueError("sampled completions exceed surrounding write counters")
            event["written_upper_bound"]=upper
            event["counter_bracket_us"]=[times[outer_l],times[outer_r]]
        events.append(event)
    return {"navigation":events,
            "push_receive_to_call_us":summarize([x["receive_to_push_us"] for x in events if "receive_to_push_us" in x]),
            "touch_timestamp_to_receive_us":summarize([x["touch_timestamp_to_receive_us"] for x in events if "touch_timestamp_to_receive_us" in x]),
            "push_native_us":summarize([x["native_us"] for x in events if x["op"]=="push"]),
            "push_full_us":summarize([x["total_us"] for x in events if x["op"]=="push" and x["result"]=="finished"]),
            "pop_full_us":summarize([x["total_us"] for x in events if x["op"]=="pop" and x["result"]=="finished"])}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recovery",type=Path)
    parser.add_argument("boot",type=uuid.UUID)
    args=parser.parse_args()
    boot=str(args.boot).upper()
    lines,current,following=read_console(args.recovery,CAPTURE["records_for"](args.recovery),boot)
    if not lines:
        parser.error("requested boot has no committed console observations")
    print(json.dumps(dict(boot=boot,current=current,following=following,**analyze(lines)),indent=2))
if __name__=="__main__":
    main()
