from pathlib import Path
import difflib

out = Path(__file__).resolve().parent
name = 'NativeBridgeMetalFrontend.mm'
base = (out.parent / 'queue-v2/candidate' / name).read_text()
s = base

def replace(old, new):
    global s
    assert s.count(old) == 1, old
    s = s.replace(old, new)

replace(' std::vector<pongsurface::HeldSurface> displayHandoffs;','''@private
 bool _submissionDecided;
 unsigned _submissionWaiters;
@protected
 std::vector<pongsurface::HeldSurface> displayHandoffs;''')
replace('- (void)waitForResourceHandoff;', '''- (void)publishSubmissionDecision;
- (void)waitForSubmissionDecision;
- (void)waitForResourceHandoff;''')
replace('- (void)didSchedule {\n [self tracePhase:2];','''- (void)didSchedule {
 // The runtime can deliver scheduling before its commit call returns.
 [self publishSubmissionDecision];
 [self tracePhase:2];''')
replace(''' if(self.committed){NBLOG(@"native-metal: commit twice");return;}
 [self tracePhase:1];
 self.committed=YES;
 self.committedUs=nowUs();''',''' @synchronized(self){
  if(self.committed){NBLOG(@"native-metal: commit twice");return;}
  dispatch_group_enter(_handlers);
  dispatch_group_enter(_schedulingHandlers);
  self.committedUs=nowUs();
  self.committed=YES;
 }
 [self tracePhase:1];''')
replace(''' dispatch_group_enter(_handlers);
 dispatch_group_enter(_schedulingHandlers);
 @synchronized(gInFlight)''',''' @synchronized(gInFlight)''')
replace('   if(nmb_command_buffer_commit(_handle))return;','''   if(nmb_command_buffer_commit(_handle)){
    [self publishSubmissionDecision];
    return;
   }''')
replace(' self.failedLocally=YES;gCommitFailures++;',''' self.failedLocally=YES;
 [self publishSubmissionDecision];
 gCommitFailures++;''')
replace('''- (void)waitForResourceHandoff {
 pthread_mutex_lock''','''// Until the frontend either submits or rejects this buffer, its runtime
// handle has no completion to wait for. Only contenders enter the sleep path.
- (void)publishSubmissionDecision {
 if(__atomic_load_n(&_submissionDecided,__ATOMIC_ACQUIRE))return;
 pthread_mutex_lock(&gResourceHandoffMutex);
 __atomic_store_n(&_submissionDecided,true,__ATOMIC_RELEASE);
 if(_submissionWaiters)pthread_cond_broadcast(&gResourceHandoffChanged);
 pthread_mutex_unlock(&gResourceHandoffMutex);
}
- (void)waitForSubmissionDecision {
 if(__atomic_load_n(&_submissionDecided,__ATOMIC_ACQUIRE))return;
 pthread_mutex_lock(&gResourceHandoffMutex);
 ++_submissionWaiters;
 while(!__atomic_load_n(&_submissionDecided,__ATOMIC_ACQUIRE))
  pthread_cond_wait(&gResourceHandoffChanged,&gResourceHandoffMutex);
 --_submissionWaiters;
 pthread_mutex_unlock(&gResourceHandoffMutex);
}
- (void)waitForResourceHandoff {
 pthread_mutex_lock''')
replace(' if(!self.failedLocally && nmb_command_buffer_wait(_handle,0)!=0){',''' [self waitForSubmissionDecision];
 if(!self.failedLocally && nmb_command_buffer_wait(_handle,0)!=0){''')
replace(' if(!self.failedLocally && !nmb_command_buffer_wait_scheduled(_handle)){',''' [self waitForSubmissionDecision];
 if(!self.failedLocally && !nmb_command_buffer_wait_scheduled(_handle)){''')
replace(' NBCommandBuffer *commandBuffer=(__bridge_transfer NBCommandBuffer *)context;',''' NBCommandBuffer *commandBuffer=(__bridge_transfer NBCommandBuffer *)context;
 [commandBuffer publishSubmissionDecision];''')
(out/name).write_text(s)
(out/'0002-publish-submission-outcome.patch').write_text(''.join(difflib.unified_diff(
    base.splitlines(True),s.splitlines(True),'a/'+name,'b/'+name)))
