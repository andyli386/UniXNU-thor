from pathlib import Path
import hashlib
base=Path(__file__).resolve().parent
p=base.parent/'v172-console-staging/console-v172.c'
s=p.read_text()
def replace(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
replace('static bool append_bytes(', '#include "swipe_runtime.h"\n\nstatic bool append_bytes(')
replace('    struct console_packet packet;', '''    struct swipe_channel channel;
    struct swipe_stream stream = {0};
    bool monitor = swipe_channel_init(&channel, "runningboardd");
    if (monitor) swipe_record(&channel,"startup",0,0,0,0,0);
    struct console_packet packet;''')
replace('            if (packet.start != cursor) {','''            if (packet.start != cursor) {
                if (monitor) swipe_discontinuity(&stream);''')
replace('                if (!append_bytes(file, packet.bytes, count)) goto done;', '''                if (monitor) swipe_bytes(&stream,packet.bytes,count,swipe_publish,&channel);
                if (!append_bytes(file, packet.bytes, count)) goto done;''')
replace('        if (caught_up && at_line_boundary && now >= next_status) {','''        if (monitor && caught_up && !read_failed)
            swipe_tick(&stream.watch,now*1000,swipe_publish,&channel);
        if (caught_up && at_line_boundary && now >= next_status) {''')
replace('    if (geteuid() != 0 || !program || strcmp(program, "runningboardd") != 0) return;', '''    if (!program) return;
    const char *role = NULL;
    if (!strcmp(program,"SpringBoard")) role = "SpringBoard";
    else if (!strcmp(program,"backboardd")) role = "backboardd";
    else if (geteuid()!=0 || strcmp(program,"runningboardd")) return;
    uid_t uid=geteuid();
    if (uid!=0 && uid!=501) return;''')
replace('        (void)pthread_create(&thread, &attributes, read_console, NULL);',
'''        (void)pthread_create(&thread, &attributes, role ? swipe_consume : read_console, (void *)role);''')
replace('        sleep(read_failed && !dirty ? 10 : 1);', '''        // Follow an ongoing gesture at 8 Hz so its early receipt can reach disk
        // before the next foreground scheduler or compositor stall.
        uint64_t us=monotonic_ms()*1000;
        if (monitor && stream.watch.last_input && us>=stream.watch.last_input &&
            us-stream.watch.last_input<=4000000) usleep(125000);
        else sleep(read_failed && !dirty ? 10 : 1);''')
replace('Pong console capture V172 poll_ms=1000 sync_ms=%u status_ms=%u',
        'Pong console capture V172 poll_ms=1000 active_poll_ms=125 sync_ms=%u status_ms=%u')
(base/'console-v201.c').write_text(s)
