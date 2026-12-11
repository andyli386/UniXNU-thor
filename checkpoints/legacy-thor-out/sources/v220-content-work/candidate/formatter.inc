static bool swipe_record_with_main(struct swipe_channel *c,const char *stage,uint64_t event,unsigned reason,
                         uint64_t contact,uint64_t swap,uint64_t sample,const struct swipe_monitor *watch,const struct thor_main_receipt *receipt)
{
    char line[thor_line_max+1];
    int n=snprintf(line,sizeof(line),
        "thor-swipe-v205 role=%s boot=%s pid=%d stage=%s event_us=%llu reason=%u contact=%llu swap=%llu sample_us=%llu\n",
        c->role,c->boot,getpid(),stage,(unsigned long long)event,reason,
        (unsigned long long)contact,(unsigned long long)swap,(unsigned long long)sample);
    if (n<=0 || (size_t)n>=sizeof(line)) return false;
    if (watch) {
        int m=snprintf(line+n-1,sizeof(line)-(size_t)n+1,
            " enq=%llu written=%llu write_us=%llu done_us=%llu frame=%llu panel_us=%llu scan_us=%llu\n",
            (unsigned long long)watch->enqueued,(unsigned long long)watch->written,
            (unsigned long long)watch->write_at,(unsigned long long)watch->done_at,
            (unsigned long long)watch->frame,(unsigned long long)watch->panel_at,
            (unsigned long long)watch->scan_at);
        if (m<=0 || (size_t)m>=sizeof(line)-(size_t)n+1) return false;
        n+=m-1;
        /* Preserve the original line (including its newline) on short slots. */
        const struct swipe_rgb_run *r=&watch->rgb;
        if (r->count && !receipt) {
            size_t room=sizeof(line)-(size_t)n+1;
            int bytes=snprintf(line+n-1,room,
                " fp=%016llx fp_swap=%u/%u fp_us=%llu/%llu fp_n=%u\n",
                (unsigned long long)r->fp,r->first_swap,r->last_swap,
                (unsigned long long)r->first_at,(unsigned long long)r->last_at,r->count);
            if (bytes>0 && (size_t)bytes<room) n+=bytes-1;
            else { line[n-1]='\n'; line[n]=0; }
        }
    }
    if (receipt) {
        char suffix[240];
        size_t room=sizeof(line)-(size_t)n+1;
        size_t bytes=thor_main_suffix(suffix,room<sizeof(suffix)?room:sizeof(suffix),receipt,event,sample);
        if (bytes) { memcpy(line+n-1,suffix,bytes+1); n+=(int)bytes-1; }
    }
    if (c->fd<0) c->fd=thor_stall_open(c->role,c->boot);
    return c->fd>=0 && thor_stall_write(c->fd,line,(size_t)n);
}
