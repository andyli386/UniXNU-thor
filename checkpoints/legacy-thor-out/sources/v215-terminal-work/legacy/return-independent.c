#include <stdint.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "swipe_watch.h"
enum {thor_line_max=512,NOTIFY_STATUS_OK=0};
struct swipe_channel {int return_token;unsigned n;char key[8],last[513];};
static bool return_subscribe(struct swipe_channel *c){(void)c;return true;}
static int notify_set_state(int tok,uint64_t e){(void)tok;(void)e;return 0;}
static int notify_post(const char *k){(void)k;return 0;}
static bool swipe_image_line(struct swipe_channel *c,const char *s){c->n++;snprintf(c->last,sizeof(c->last),"%s",s);return true;}
#include "return_runtime.h"
enum {T=10000000};
struct run {struct swipe_channel sink;struct swipe_stream stream;struct return_packet p;};
static void reset(struct run *r){memset(r,0,sizeof(*r));r->p.channel=&r->sink;r->p.now=T+10002;}
#define ROLE(t,p,f,n) "THOR APP ROLE V205: at_us=" #t " pid=" #p " foreground=" #f " name=" #n "\n"
#define EDGE(t,typ,f,c) "PONG INPUT[41]: Pong Touch: edge type=" #typ " event_us=" #t " finger=" #f " contact=" #c " x=200 y=300 max_dx=6 max_dy=3 sent=1\n"
#define FRAME(t,e,r,d,s) "PONG TOUCH FRAME: swap=" #s " touch_us=" #t " enqueue_us=" #e " ready_us=" #r " done_us=" #d "\n"
#define BG ROLE(10000000,9,0,Podcasts)
#define FG ROLE(10000450,10,1,Clock)
#define DOWN EDGE(10000100,1,0,74)
#define UP EDGE(10000300,3,0,74)
#define WRITE FRAME(10000300,10000312,10000361,10000398,91)
#define OTHER FRAME(10000320,10000330,10000340,10000350,98)
static void feed(struct run *r,const char *p,size_t n){swipe_read_lines(&r->stream,p,n,return_received,&r->p);return_flush(&r->p);}
static void chunks(struct run *r,const char *p,unsigned size){size_t n=strlen(p);for(size_t at=0;at<n;at+=size)feed(r,p+at,n-at>size?size:n-at);}
static unsigned failed;
static void ck(bool ok,const char *name){printf("%s %s\n",ok?"pass":"FAIL",name);if(!ok)failed++;}
int main(void){
struct run r;bool all=true;
for(unsigned c=1;c<1200;c++){reset(&r);chunks(&r,BG DOWN UP WRITE FG,c);
if(!(r.p.state.down==T+100 && r.p.state.up==T+300 && r.p.state.frame_at==T+398 && r.p.state.swap==91 && r.p.state.next_pid==10 && strstr(r.sink.last,"done_us=10000398") && strstr(r.sink.last,"up_us=10000300"))){all=false;break;}}
ck(all,"1199 console packet sizes, merged receipt integrity");
reset(&r);chunks(&r,BG DOWN WRITE UP FG,37);ck(r.p.state.frame_at==T+398,"frame before up");
reset(&r);chunks(&r,BG UP DOWN WRITE FG,37);ck(r.p.state.up==T+300 && r.p.state.frame_at==T+398,"up before down");
reset(&r);chunks(&r,BG FG DOWN UP WRITE,37);ck(r.p.state.down==T+100 && r.p.state.next_at==T+450,"foreground arrived before earlier timestamped down");
reset(&r);chunks(&r,BG WRITE UP DOWN FG,37);ck(r.p.state.frame_at==T+398,"frame before processing either contact edge");
reset(&r);chunks(&r,BG DOWN WRITE OTHER UP FG,37);ck(r.p.state.frame_at==T+398 && r.p.state.swap==91,"matching frame among interleaved unrelated frames");
reset(&r);chunks(&r,BG DOWN EDGE(10000201,3,1,74) EDGE(10000202,3,0,75) EDGE(10000203,1,0,80) OTHER UP FG,55);
ck(r.p.state.down==T+100 && r.p.state.contact==74 && r.p.state.up==T+300 && !r.p.state.frame_at,"wrong ID/finger, retap, unrelated write");
reset(&r);chunks(&r,BG,10);return_tick(&r.p.state,T+5000001,return_collect,&r.p);return_flush(&r.p);
ck(r.p.state.active && strstr(r.sink.last,"awaiting-input"),"quiet five-second interval");
r.p.now=T+13000000;chunks(&r,EDGE(22998000,1,1,4),100);ck(r.p.state.down==T+12998000,"fresh down after waiting 12 seconds");
return_tick(&r.p.state,T+15000001,return_collect,&r.p);return_flush(&r.p);ck(!r.p.state.active && strstr(r.sink.last,"window-end"),"two-second window ends without diagnosing freeze");
reset(&r);chunks(&r,ROLE(10000020,9,0,Podcasts) ROLE(10000005,55,0,Other) EDGE(10000099,1,30,12) EDGE(10999999,1,0,12) EDGE(9999800,1,0,12),31);
ck(!r.p.state.down && r.p.state.app_pid==9,"future, regressions, invalid finger");
reset(&r);r.p.now=T+5000001;chunks(&r,BG,5);ck(!r.p.state.active,"reject stale role");
reset(&r);chunks(&r,BG ROLE(10000100,8,1,Clock) EDGE(10000150,1,0,75),13);ck(!r.p.state.down,"later touch after real foreground is not associated");
reset(&r);chunks(&r,BG DOWN UP FG ROLE(10000600,10,0,Clock) EDGE(10000700,1,1,75) ROLE(10000750,11,1,Music),5000);
ck(r.sink.n==2 && r.p.state.app_pid==10 && r.p.state.next_pid==11 && strstr(r.sink.last,"bg_us=10000600") && strstr(r.sink.last,"down_us=10000700"),"two consecutive contexts in same packet");
reset(&r);chunks(&r,BG DOWN FRAME(10000100,10000099,10000300,10000350,6) FRAME(10000100,10000200,10000240,10000217,7) OTHER,19);
ck(!r.p.state.frame_at,"malformed timing or wrong touch does not become written frame");
reset(&r);feed(&r,DOWN,16);swipe_discontinuity(&r.stream);chunks(&r,DOWN+16,23);ck(!r.p.state.down && !r.sink.n,"gap cannot splice an old line");
reset(&r);chunks(&r,BG,100);
for(unsigned i=0;i<9;i++){char buf[256];unsigned t=T+500+i*10;
snprintf(buf,sizeof(buf),"PONG TOUCH FRAME: swap=%u touch_us=%u enqueue_us=%u ready_us=%u done_us=%u\n",i+1,t,t+1,t+2,t+3);chunks(&r,buf,31);}
chunks(&r,EDGE(10000500,1,0,74),13);
ck(r.p.state.evicted_frames==1 && !r.p.state.frame_at && strstr(r.sink.last,"evicted=1"),"candidate evicted explicitly; no invented frame");
reset(&r);r.p.now=611087129;
chunks(&r,ROLE(611086129,306,0,Podcasts),17);
ck(r.p.state.active && !r.p.state.down && !strcmp(r.p.state.app_name,"Podcasts") && strstr(r.sink.last,"bg_us=611086129"),"role normalized from 650C/seq778 arms for this boot; no inference about a later tap");
printf("failures=%u\n",failed);return failed!=0;}
