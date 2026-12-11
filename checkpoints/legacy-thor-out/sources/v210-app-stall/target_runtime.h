/* Two retained words keep a fast role transition from overwriting the exec receipt.
 * An unrelated app becoming focal cancels only the late observation. */
static bool target_subscribe(struct swipe_channel *c,unsigned lane) {
    if (c->target_token[lane]>=0) return true;
    int token;
    if (notify_register_check(c->target_key[lane],&token)!=NOTIFY_STATUS_OK) return false;
    c->target_token[lane]=token;
    return true;
}
static void target_post(struct swipe_channel *c,unsigned lane,uint64_t word) {
    if (target_subscribe(c,lane) && notify_set_state(c->target_token[lane],word)==NOTIFY_STATUS_OK)
        (void)notify_post(c->target_key[lane]);
}
static void target_publish(struct swipe_channel *c,const struct swipe_monitor *s,bool is_exec) {
    uint64_t word=s->target.word, at=word>>target_shift;
    if (!capture_fresh(capture_event_us(),at,4000000)) return;
    if (is_exec) {
        char line[thor_line_max+1];
        int n=snprintf(line,sizeof(line),"thor-target-v210 role=runningboardd boot=%s pid=%d stage=exec-image event_us=%llu app_pid=%u name=%s\n",
            c->boot,getpid(),(unsigned long long)at,(unsigned)(word&target_pid_mask),s->target_name);
        if (n>0 && (size_t)n<sizeof(line)) (void)swipe_image_line(c,line);
        target_post(c,0,word);
    }
    target_post(c,1,word);
}
static void target_consume(struct swipe_channel *c,struct target_schedule *s,unsigned lane) {
    if (!target_subscribe(c,lane)) return;
    int changed=0;
    if (notify_check(c->target_token[lane],&changed)!=NOTIFY_STATUS_OK) return;
    uint64_t word=s->word;
    if (changed || c->target_read[lane]) {
        c->target_read[lane]=true;
        if (notify_get_state(c->target_token[lane],&word)!=NOTIFY_STATUS_OK) return;
        c->target_read[lane]=false;
    }
    if (!word || (word==s->word && !s->early && !s->late)) return;
    uint64_t now=capture_event_us();
    unsigned reason=target_due(s,word,now,lane==0);
    if (!reason) return;
    uint64_t event=word>>target_shift;
    unsigned pid=(unsigned)(word&target_pid_mask);
    bool saved=thor_snapshot_target(c->role,c->boot,event,reason,pid,now);
    swipe_record(c,saved?"stack-complete":"stack-failed",event,reason,0,0,capture_event_us(),NULL);
}
