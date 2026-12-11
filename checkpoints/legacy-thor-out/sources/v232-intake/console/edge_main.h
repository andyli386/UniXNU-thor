#ifndef THOR_EDGE_MAIN_H
#define THOR_EDGE_MAIN_H
/* Input is the same ordered, complete-line kernel console stream as swipe_watch.
 * A completed bottom-edge contact is an observation, not a completed Home action. */
struct edge_down { uint64_t at,id,x,y; unsigned pid; };
struct edge_source {
    struct focus_target foreground;
    struct edge_down finger[16];
};
static uint64_t edge_line(struct edge_source *s,const char *line,uint64_t now) {
    uint64_t at,pid,fg,type,id,finger,x,y,bits,sent;
    const char *tag=strstr(line,"THOR APP ROLE V205: ");
    if (tag) {
        if (swipe_field(tag," at_us=",&at) && swipe_field(tag," pid=",&pid) &&
            pid<=focus_pid_mask && swipe_field(tag," foreground=",&fg) && fg<=1)
            (void)focus_target_update(&s->foreground,at,(unsigned)pid,(int)fg);
        return 0;
    }
    tag=strstr(line,"Pong Touch: edge ");
    if (!tag || !swipe_field(tag," event_us=",&at) || !at || at>now ||
        !swipe_field(tag," type=",&type) || !swipe_field(tag," contact=",&id) || !id ||
        !swipe_field(tag," finger=",&finger) || finger>=16 ||
        !swipe_field(tag," x=",&x) || x>65535 || !swipe_field(tag," y=",&y) || y>65535 ||
        !swipe_field(tag," edge_bits=",&bits) || !swipe_field(tag," sent=",&sent) || sent!=1) return 0;
    struct edge_down *d=&s->finger[finger];
    if (type==1) {
        *d=(struct edge_down){0};
        if (now-at<=2000000 && (bits&8) && y>=61440 && s->foreground.pid && s->foreground.at<=at)
            *d=(struct edge_down){at,id,x,y,s->foreground.pid};
        return 0;
    }
    if (type!=3 || d->id!=id || at<=d->at) return 0;
    struct edge_down down=*d;
    *d=(struct edge_down){0};
    int dy=(int)down.y-(int)y, dx=(int)x-(int)down.x;
    /* Console packets may contain both endpoints after one idle poll. Freshness of
     * the release controls whether sampling is still useful; the paired contact
     * itself must independently fit the accepted one-second gesture interval. */
    if (now-at>1000000 || at-down.at>1000000 || dy<1024 || dy<abs(dx)) return 0;
    struct focus_target origin={.at=at,.pid=down.pid};
    return focus_word(&origin);
}
#endif
