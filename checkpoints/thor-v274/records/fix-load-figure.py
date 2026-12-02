#!/usr/bin/env python3
"""fix-load-figure.py <kernel274.py> <mkv274.py> <docs274.py>: the load with the panel off was read at first as 1.2 to 1.5
seconds of processor time a SECOND; the line of the load rule says "the 10 s before: ...; all processes 1455 ms", so it is
1.2 to 1.5 seconds every TEN seconds, a seventh of a second in each.  The crash loop of MessagesBlastDoorService is a small
part of that (on v269 one such launch cost 13 to 22 ms), and the heat with the panel on is elsewhere: the GPU at a fixed
900 MHz, the governor at its top rows, and the cost of a frame.  Every text that said otherwise is corrected (exact anchors;
a second run refuses)."""
import sys
from pathlib import Path

kernel, version, docs = (Path(a) for a in sys.argv[1:4])


def mend(path, pairs):
    s = path.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, (path.name, s.count(old), old[:80])
        s = s.replace(old, new)
    path.write_text(s)
    print(path.name, len(pairs))


mend(kernel, [
    ('''      (four deaths by a crash signal within five seconds) never saw it.  With the panel off the system used 1.2 to 1.5
      seconds of processor time a second for half an hour.  A process that ends within its first second without success
''', '''      (four deaths by a crash signal within five seconds) never saw it.  (With the panel off the system used 1.2 to 1.5
      seconds of processor time every ten seconds for half an hour, a seventh of a second in each second; the loop is a
      small part of that.)  A process that ends within its first second without success
'''),
    (''' * record: too seldom for the rule above, and not a death by a crash signal to it.  With the panel off the system used
 * 1.2 to 1.5 seconds of processor time a second for half an hour.  Eight such ends, each within a minute of the one
''', ''' * record: too seldom for the rule above, and not a death by a crash signal to it.  With the panel off the system used
 * 1.2 to 1.5 seconds of processor time every ten seconds for half an hour.  Eight such ends, each within a minute of the one
'''),
    ('''           'for ten minutes (MessagesBlastDoorService was started every ten seconds of the first session of v273, and with the panel off '
           'the system used a second and a half of processor time a second: the heat), the sandbox answers the sysctl that tells user space '
''', '''           'for ten minutes (MessagesBlastDoorService was started every ten seconds of the first session of v273), the sandbox answers the sysctl that tells user space '
'''),
])

mend(version, [
    ('''title = ("Thor v274 - what the first session of v273 showed, mended: the helper of Messages that was started every ten seconds (the heat with "
         "the panel off), the globe's key (the emoji path), the file service of the modem (served), the page cache that stopped reporting; on v273, "
''', '''title = ("Thor v274 - what the first session of v273 showed, mended: the helper of Messages that was started every ten seconds (a crash loop), "
         "the globe's key (the emoji path), the file service of the modem (served), the page cache that stopped reporting; on v273, "
'''),
    ('''    "The heat: MessagesBlastDoorService (bsd/kern/thor_storm.h, bsd/kern/kern_exit.c). The helper is started every ten seconds and ends within its first 65 milliseconds: “BlastDoor/Sandbox.swift:62: Fatal error: BlastDoor cannot run unsandboxed.”, 191 times in the session. With the panel off the system used 1.2 to 1.5 seconds of processor time every second for half an hour (runningboardd 300 ms, backboardd 235, kernel_task 230, launchd 100, mobileassetd 105, notifyd 85, logd 55 in each second). The rule of v251 never saw it:''',
     '''    "A crash loop every ten seconds: MessagesBlastDoorService (bsd/kern/thor_storm.h, bsd/kern/kern_exit.c). The helper is started every ten seconds and ends within its first 65 milliseconds: “BlastDoor/Sandbox.swift:62: Fatal error: BlastDoor cannot run unsandboxed.”, 191 times in the session. With the panel off the system used 1.2 to 1.5 seconds of processor time every TEN seconds for half an hour (a seventh of a second in each second: runningboardd 32, backboardd 23, kernel_task 23, launchd 10, mobileassetd 10, notifyd 8, logd 5 ms). That line was read at first as ten times that, and the loop was taken for the heat with the panel off. It is not: on v269's long session one such launch cost 13 to 22 ms in its second, so the loop is a small part of the seventh; what else spent it there (the first half hour after a flash) is not known. The heat the user feels is with the panel on: the GPU at a fixed 900 MHz, the governor at its top rows, and the processor time of a frame (below). The rule of v251 never saw the loop:'''),
    ('''That ends the loop's cost after 80 seconds of every ten minutes.''', '''That ends the loop after 80 seconds of every ten minutes.'''),
    ('''dropped frames (during a touch the three clusters are at their top frequencies with a load of 81 to 100 and all processes use 1.7 to 3.3 s of processor time a second: the system is compute-bound); the 50 ms tap delay.''',
     '''the heat with the panel on (the GPU at a fixed 900 MHz, drivers/PongAdreno/PongAdrenoPlatform.cpp; the governor at its top rows; the GPU clock and the governor were the next candidates for this version and are not in it); dropped frames (during a touch the three clusters are at their top frequencies with a load of 81 to 100 and all processes use 1.7 to 3.3 s of processor time a second: the system is compute-bound); the 50 ms tap delay.'''),
    ('''               "rule above never saw it, and with the panel off the system used 1.2 to 1.5 s of processor time a second for half an hour. A "
''', '''               "rule above never saw it.  (With the panel off the system used 1.2 to 1.5 s of processor time every ten seconds for half an hour: the loop is a small part of that.)  A "
'''),
])

mend(docs, [
    ('''    "  asked for its file service seven times. (1) **The heat:** MessagesBlastDoorService was started every ten seconds and ended\\n"
    "  within 65 ms (“BlastDoor cannot run unsandboxed.”), 191 times in 37 minutes, and with the panel off the system used 1.2 to\\n"
    "  1.5 s of processor time a second. The rule of v251 never saw it (no core-generating signal reaches the kernel's record). A\\n"
''', '''    "  asked for its file service seven times. (1) **A crash loop every ten seconds:** MessagesBlastDoorService was started every ten\\n"
    "  seconds and ended within 65 ms (“BlastDoor cannot run unsandboxed.”), 191 times in 37 minutes. (With the panel off the system\\n"
    "  used 1.2 to 1.5 s of processor time every ten seconds; the loop is a small part of that, and the heat with the panel on is\\n"
    "  elsewhere: the GPU at a fixed 900 MHz, the governor, the cost of a frame.) The rule of v251 never saw it (no core-generating\\n"
    "  signal reaches the kernel's record). A\\n"
'''),
    ('''so the rule of v251 never saw it; with the panel off the system used 1.2 to 1.5 s of processor time a second for half an hour. BlastDoor reads''',
     '''so the rule of v251 never saw it; with the panel off the system used 1.2 to 1.5 s of processor time every ten seconds for half an hour, of which the loop is a small part (the line was read at first as a second and a half a second: it is not). BlastDoor reads'''),
    ('''the exit watchdog of Settings, the 50 ms tap delay, the SIM slots in fault."]''',
     '''the exit watchdog of Settings, the 50 ms tap delay, the SIM slots in fault; the heat with the panel on (the GPU at a fixed 900 MHz, the governor at its top rows, the processor time of a frame)."]'''),
    ('''with THOR LOAD V264 while the panel is off: under 0.5 s of processor time a second;''',
     '''with THOR LOAD V264 while the panel is off (its figures are for the ten seconds before: 1200 to 1600 ms on v273): what they are without the loop;'''),
])
print('the load figure corrected')
