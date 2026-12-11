from pathlib import Path
def edit(file,changes):
 p=Path(file);s=p.read_text()
 for a,b in changes:
  assert s.count(a)==1,(file,a);s=s.replace(a,b)
 p.write_text(s)
edit('return225.h',[('PC225_LOCAL unsigned return225_edge','PC225_LOCAL void return225_invalidate_edge(void);\nPC225_LOCAL bool return225_room(void);\nPC225_LOCAL unsigned return225_edge')])
edit('return225.c',[('static unsigned start(uint64_t','void return225_invalidate_edge(void){latest=0;}\nbool return225_room(void){return used<Events;}\nstatic unsigned start(uint64_t')])
edit('build-settings-trace.sh',[('tap_pc225.c -o','tap_pc225.c return225.c -o')])
edit('window_cpu223.m',[
 ('#include "tap_pc225.h"','#include "tap_pc225.h"\n#include "return225.h"\n#include <math.h>'),
 ('UIEventTypeTouches=0, UITouchPhaseEnded=3','UIEventTypeTouches=0,UITouchPhaseBegan=0,UITouchPhaseMoved=1,UITouchPhaseEnded=3,UITouchPhaseCancelled=4'),
 ('@interface UITouch:NSObject','@interface UITouch:NSObject\n-(CGPoint)locationInView:(UIWindow *)window;'),
 ('@interface UIWindow:NSObject','@interface UIWindow:NSObject\n@property(nonatomic,assign) CGRect bounds;'),
 ('static void observe_window(UIWindow','static void observe_event223(UIWindow'),
 ('void match_window_cpu223(', '#include "edge_window225.inc"\n\nvoid match_window_cpu223(')])
edit('navigation_completion185.h',[('void *context, navigation_observer observer);','void *context, navigation_observer observer, unsigned return_token);')])
edit('navigation_completion185.m',[
 ('#include "navigation_completion185.h"','#include "navigation_completion185.h"\n#include "return225.h"\n\nstatic void finish(id unused,void *ctx,navigation_observer observer,unsigned token,enum navigation_outcome outcome)\n{\n    (void)unused;\n    if(observer)observer(ctx,outcome);\n    if(token)return225_outcome(token,outcome);\n}'),
 ('void *context, navigation_observer observer)','void *context, navigation_observer observer,unsigned return_token)'),
 ('    BOOL registered =','    if(!pushing && [coordinator isInteractive])return_token=return225_interactive(return_token);\n    BOOL registered ='),
 ('observer(context, NAV_NOT_ANIMATED);','finish(nil,context,observer,return_token,NAV_NOT_ANIMATED);'),
 ('observer(context, NAV_NO_COORDINATOR);','finish(nil,context,observer,return_token,NAV_NO_COORDINATOR);'),
 ('observer(context, NAV_OTHER_TARGET);','finish(nil,context,observer,return_token,NAV_OTHER_TARGET);'),
 ('observer(context, [result isCancelled] ? NAV_CANCELLED : NAV_FINISHED);','finish(nil,context,observer,return_token,[result isCancelled] ? NAV_CANCELLED : NAV_FINISHED);'),
 ('observer(context, NAV_DECLINED);','finish(nil,context,observer,return_token,NAV_DECLINED);')])
edit('navigation_completion185.m',[('finish(id unused,void *ctx','finish(void *ctx'),('    (void)unused;\n',''),('finish(nil,context,observer,return_token,NAV_NOT_ANIMATED)','finish(context,observer,return_token,NAV_NOT_ANIMATED)'),('finish(nil,context,observer,return_token,NAV_NO_COORDINATOR)','finish(context,observer,return_token,NAV_NO_COORDINATOR)'),('finish(nil,context,observer,return_token,NAV_OTHER_TARGET)','finish(context,observer,return_token,NAV_OTHER_TARGET)'),('finish(nil,context,observer,return_token,[result','finish(context,observer,return_token,[result'),('finish(nil,context,observer,return_token,NAV_DECLINED)','finish(context,observer,return_token,NAV_DECLINED)')])
edit('settings_trace18.c',[
 ('#include "tap_pc225.h"','#include "tap_pc225.h"\n#include "return225.h"'),
 ('    settings_pc225_init(main_thread,trace_queue,report);','    settings_pc225_init(main_thread,trace_queue,report);\n    return225_init(main_thread);'),
 ('    struct trace_span *span = begin_span(self, NAV_PUSH, controller);','    if(pthread_main_np()){return225_invalidate_edge();return225_enable();}\n    struct trace_span *span = begin_span(self, NAV_PUSH, controller);'),
 ('true, animated, span, navigation_finished);','true, animated, span, navigation_finished,0);'),
 ('    struct trace_span *span = begin_span(self, NAV_POP, nil);','    bool main=pthread_main_np();\n    unsigned token=main?return225_pop_enter():0;\n    struct trace_span *span = begin_span(self, NAV_POP, nil);'),
 ('    if (span)\n        observe_navigation_completion(self, result, false, animated, span, navigation_finished);','    if(token)return225_pop_return(token);\n    if (span || token || (main && return225_watching() && return225_room()))\n        observe_navigation_completion(self,result,false,animated,span,span?navigation_finished:NULL,token);')])
