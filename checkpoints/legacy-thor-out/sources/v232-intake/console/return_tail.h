#ifndef THOR_RETURN_TAIL_H
#define THOR_RETURN_TAIL_H

/* All times are mach_absolute_time converted to microseconds. The named
 * foreground role is an independently observed transition, never an icon ID. */
struct return_frame_candidate { uint64_t touch, done, swap; };
struct return_tail {
    uint64_t background, down, up, contact, finger, frame_at, swap, next_at;
    uint64_t last_role;
    struct return_frame_candidate pending_frames[8];
    unsigned evicted_frames;
    uint64_t early_up, early_contact, early_finger, early_fg;
    unsigned app_pid, next_pid, dx, dy, early_dx, early_dy, early_pid;
    char app_name[32], next_name[32], early_name[32];
    bool active, reported_no_down;
};
typedef void (*return_emit)(const char *,const struct return_tail *,uint64_t,void *);
static bool return_fresh(uint64_t now,uint64_t at) {
    return at && now>=at && now-at<=5000000;
}
static bool return_within(const struct return_tail *s,uint64_t at) {
    uint64_t base=s->down?s->down:s->background;
    return s->active && at>=base && (!s->down || at-base<=2000000u);
}
static void return_tick(struct return_tail *s,uint64_t now,return_emit emit,void *arg) {
    uint64_t base=s->down?s->down:s->background;
    if (s->active && !s->down && s->early_fg && now>=s->early_fg && now-s->early_fg>=2000000) {
        emit("foreground-before-tap",s,s->early_fg,arg);
        s->active=false;
    } else if (s->active && !s->down && !s->reported_no_down && now>=base && now-base>=5000000) {
        s->reported_no_down=true;
        emit("awaiting-input",s,now,arg);
    } else if (s->active && now>=base && !return_within(s,now)) {
        emit("window-end",s,now,arg);
        s->active=false;
    }
}
static bool return_name(char dest[32],const char *tag) {
    const char *name=strstr(tag," name=");
    if (!name) return false;
    name+=6;
    size_t len=strcspn(name,"\r\n");
    if (!len || len>=32) return false;
    for (size_t i=0;i<len;i++) {
        unsigned char b=(unsigned char)name[i];
        dest[i]=b>=33 && b<=126?(char)b:'_';
    }
    dest[len]=0;
    return true;
}
static void return_match_frame(struct return_tail *s,uint64_t touch,return_emit emit,void *arg) {
    if (s->frame_at) return;
    for (size_t i=0;i<sizeof(s->pending_frames)/sizeof(s->pending_frames[0]);i++) {
        const struct return_frame_candidate *f=&s->pending_frames[i];
        if (f->touch==touch && return_within(s,f->done)) {
            s->frame_at=f->done; s->swap=f->swap;
            emit("frame",s,f->done,arg);
            return;
        }
    }
}
static void return_keep_frame(struct return_tail *s,uint64_t touch,uint64_t done,uint64_t swap) {
    size_t first=0;
    for (size_t i=0;i<sizeof(s->pending_frames)/sizeof(s->pending_frames[0]);i++) {
        struct return_frame_candidate *f=&s->pending_frames[i];
        if (f->touch==touch) {
            if (f->done>done) {f->done=done; f->swap=swap;}
            return;
        }
        if (!f->touch) {first=i; break;}
        if (f->done<s->pending_frames[first].done) first=i;
    }
    if (s->pending_frames[first].touch) ++s->evicted_frames;
    s->pending_frames[first]=(struct return_frame_candidate){touch,done,swap};
}
static void return_up(struct return_tail *s,uint64_t at,unsigned dx,unsigned dy,return_emit emit,void *arg) {
    s->up=at; s->dx=dx; s->dy=dy;
    emit("up",s,at,arg);
    return_match_frame(s,at,emit,arg);
}
static void return_line(struct return_tail *s,const char *line,uint64_t now,return_emit emit,void *arg) {
    uint64_t at,pid,fg;
    const char *tag=strstr(line,"THOR APP ROLE V205: ");
    if (tag) {
        char name[32];
        if (!swipe_field(tag," at_us=",&at) || !return_fresh(now,at) || at<=s->last_role ||
            !swipe_field(tag," pid=",&pid) || !pid || pid>INT32_MAX ||
            !swipe_field(tag," foreground=",&fg) || fg>1 || !return_name(name,tag)) return;
        s->last_role=at;
        if (!fg) {
            if (s->active && s->app_pid==pid && !s->next_pid) return;
            if (s->active) emit("superseded",s,at,arg);
            *s=(struct return_tail){.background=at,.last_role=at,.app_pid=(unsigned)pid,.active=true};
            memcpy(s->app_name,name,strlen(name)+1);
            emit("background",s,at,arg);
        } else if (s->active && at>=s->background) {
            if (!s->down) {
                /* The input bridge and task-role observer may publish in either order. */
                if (!s->early_fg) {
                    s->early_fg=at; s->early_pid=(unsigned)pid;
                    memcpy(s->early_name,name,strlen(name)+1);
                    emit("role-before-input",s,at,arg);
                }
            } else if (!return_within(s,at) || at<s->down) {
                emit("foreground-before-tap",s,at,arg);
                s->active=false;
            } else if (!s->next_at) {
                s->next_at=at;
                s->next_pid=(unsigned)pid;
                memcpy(s->next_name,name,strlen(name)+1);
                emit("foreground",s,at,arg);
            }
        }
        return;
    }
    if (!s->active) return;
    if (strstr(line,"PONG INPUT[") && strstr(line,"Pong Touch: edge ")) {
        uint64_t type,id,finger,sent,x,y,dx,dy;
        if (!swipe_field(line," event_us=",&at) || !return_fresh(now,at) ||
            !return_within(s,at) || !swipe_field(line," type=",&type) ||
            !swipe_field(line," contact=",&id) || !id || !swipe_field(line," finger=",&finger) ||
            finger>=16 || !swipe_field(line," sent=",&sent) || sent!=1 ||
            !swipe_field(line," x=",&x) || !swipe_field(line," y=",&y) || x>65535 || y>65535) return;
        if (type==1 && !s->down && at>s->background && (!s->early_fg || at<s->early_fg)) {
            s->down=at; s->contact=id; s->finger=finger;
            emit("down",s,at,arg);
            return_match_frame(s,at,emit,arg);
            if (s->early_fg && return_within(s,s->early_fg)) {
                s->next_at=s->early_fg; s->next_pid=s->early_pid;
                memcpy(s->next_name,s->early_name,strlen(s->early_name)+1);
                emit("foreground",s,s->next_at,arg);
            }
            if (s->early_up>at && return_within(s,s->early_up) &&
                s->early_contact==id && s->early_finger==finger)
                return_up(s,s->early_up,s->early_dx,s->early_dy,emit,arg);
        } else if (type==3 && !s->up && swipe_field(line," max_dx=",&dx) &&
            swipe_field(line," max_dy=",&dy) && dx<=65535 && dy<=65535) {
            if (s->down && at>s->down && id==s->contact && finger==s->finger)
                return_up(s,at,(unsigned)dx,(unsigned)dy,emit,arg);
            else if (!s->down && (!s->early_up || at>s->early_up)) {
                s->early_up=at; s->early_contact=id; s->early_finger=finger;
                s->early_dx=(unsigned)dx; s->early_dy=(unsigned)dy;
            }
        }
        return;
    }
    if (s->frame_at || (!strstr(line,"PONG TOUCH FRAME: ") && !strstr(line,"PONG TOUCH FRAME GAP: "))) return;
    uint64_t touch,enq,ready,swap;
    if (!swipe_field(line," touch_us=",&touch) || !swipe_field(line," done_us=",&at) ||
        !return_fresh(now,at) || !return_within(s,at) || !swipe_field(line," enqueue_us=",&enq) ||
        !swipe_field(line," ready_us=",&ready) || !swipe_field(line," swap=",&swap) ||
        touch<=s->background || (s->down && touch<s->down) || enq<touch || ready<enq || at<ready) return;
    if (s->down && (touch==s->down || (s->up && touch==s->up))) {
        s->frame_at=at; s->swap=swap;
        emit("frame",s,at,arg);
    } else if (!s->up) {
        return_keep_frame(s,touch,at,swap);
    }
}
#endif
