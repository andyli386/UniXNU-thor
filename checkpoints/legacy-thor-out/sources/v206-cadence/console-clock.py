"""Read v205/v206 Thor XNU kernel console prefixes using the timer frequency of the selected boot.

Use only with the ARM rtclock.c implementation that divides the subsecond tick remainder by
floor(timer_hz / 1e6) before printing with %06u. The decoded integer is a lower bound on the
timestamp to within one microsecond; event payloads retain their own unmodified clock.
"""
from pathlib import Path
import re
import runpy

common=runpy.run_path(str(Path(__file__).resolve().parent.parent/'v204-freeze-repair-final/verify-captured-trial.py'))
PREFIX=re.compile(r"^\[\s*(\d+)\.(\d{6,})\]: (.*)")
CLOCK=re.compile(r"^ArmCpu: boot CPU running with GICv3/CNTV\b.*?\bfreq=(0x[0-9a-fA-F]+|[0-9]+)\b")
USEC=1_000_000


def stamp_us(seconds, field, ticks_per_second):
    if ticks_per_second < USEC:
        raise ValueError("unsupported timer frequency")
    ticks_per_field=ticks_per_second // USEC
    lower_ticks=int(field)*ticks_per_field
    if lower_ticks >= ticks_per_second:
        raise ValueError("subsecond field outside this timer's range")
    return int(seconds)*USEC + lower_ticks*USEC//ticks_per_second


def console(root, rows, boot):
    stamps={}
    latest,successors={},set()
    rates=set()
    for family in ("PongConsole","PongConsole-v172"):
        session=None
        for suffix in (".previous.txt",".txt"):
            row=rows.get("logs/"+family+suffix)
            if row is None:
                session=None
                continue
            current=None
            for line in common["complete_lines"](common["recovered"](root,row)):
                if line.startswith("Pong console capture BEGIN"):
                    marker=common["HEADER"].match(line)
                    current=marker[1].upper() if marker else None
                    if session==boot and current and current!=boot:
                        successors.add(current)
                    session=current
                elif current==boot and (m:=PREFIX.match(line)):
                    stamps[m[1],m[2],m[3]]=None
                    rate=CLOCK.match(m[3])
                    if rate:
                        rates.add(int(rate[1],0))
            if suffix==".txt" and current:
                latest[family]=current
    if rates!={19_200_000}:
        raise ValueError(f"missing or unsupported Thor boot-CPU timer rate: {sorted(rates)}")
    frequency,=rates
    lines=sorted({(stamp_us(sec,field,frequency),body) for sec,field,body in stamps})
    return lines,latest,sorted(successors)
