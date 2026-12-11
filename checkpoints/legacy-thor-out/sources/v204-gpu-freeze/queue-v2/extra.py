new = replace_once(new, '@property(nonatomic,strong) dispatch_group_t handlers;', '@property(atomic,strong) NSObject *serialHandlerMarker;\n@property(nonatomic,strong) dispatch_group_t handlers;')
new = replace_once(new, 'static void waitForResource(id resource) {','''// Each actual serial handler destination has a distinct dispatch-specific key.
// A lookup searches the current queue's target hierarchy. The marker carries
// no reference to its queue and never changes once installed.
static NSObject *serialCompletionMarker(dispatch_queue_t queue) {
 if(!queue || ![queue conformsToProtocol:@protocol(OS_dispatch_queue_serial)])return nil;
 static char association;
 NSObject *marker=objc_getAssociatedObject(queue,&association);
 if(marker)return marker;
 @synchronized([NBQueue class]){
  marker=objc_getAssociatedObject(queue,&association);
  if(!marker){
   marker=[NSObject new];
   void *key=(__bridge void *)marker;
   dispatch_queue_set_specific(queue,key,key,nullptr);
   objc_setAssociatedObject(queue,&association,marker,OBJC_ASSOCIATION_RETAIN_NONATOMIC);
  }
 }
 return marker;
}
static void waitForResource(id resource) {''')
handoff=''' pthread_mutex_lock(&gResourceHandoffMutex);
 _resourceHandoffFinished=YES;
 if(_resourceHandoffWaiters)pthread_cond_broadcast(&gResourceHandoffChanged);
 pthread_mutex_unlock(&gResourceHandoffMutex);
'''
new=replace_once(new, handoff,'')
where=' void (^run)(void)=^{\n  NBDeliveringCompletion delivering'
new=replace_once(new,where,''' // Capture the actual destination together with its handlers. A queue's
 // completionQueue property may be reassigned after this publication.
 dispatch_queue_t queue=_queue.completionQueue;
 self.serialHandlerMarker=completedHandlers.count?serialCompletionMarker(queue):nil;
'''+handoff+where)
new=replace_once(new,' dispatch_queue_t queue=_queue.completionQueue;\n // An empty handler list',' // An empty handler list')
new=replace_once(new,' dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);',''' // Locally refused commands have no runtime completion gate. Wait until
 // host cleanup and handler destination publication have both taken place.
 if(self.failedLocally)[self waitForResourceHandoff];
 NSObject *marker=self.serialHandlerMarker;
 const void *key=(__bridge const void *)marker;
 if(key && dispatch_get_specific(key)==key &&
    dispatch_group_wait(_handlers,DISPATCH_TIME_NOW)!=0){
  NBLOG(@"native-metal: waitUntilCompleted refused on its serial completion queue");
  return;
 }
 dispatch_group_wait(_handlers,DISPATCH_TIME_FOREVER);''')
