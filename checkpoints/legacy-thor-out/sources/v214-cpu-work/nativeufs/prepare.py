from pathlib import Path
import difflib
w=Path(__file__).resolve().parent
base=w.parents[1]/'v213-unified/device'
rel='drivers/NativeUfs/PongUfsTransport.cpp'
orig=(base/rel).read_text()
s=orig
def change(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
change('  IOReturn result = kIOReturnSuccess;\n  IOLockLock(mutex);','  IOReturn result = kIOReturnSuccess;\n  bool shortDescriptorCopy = false;\n  IOLockLock(mutex);')
change('        if (copied != take) result = kIOReturnUnderrun;\n        else if (write)', '''        if (copied != take) {
          // A short caller copy does not affect UFS transport ownership. On a
          // read, count bytes delivered. On a write, never submit this chunk.
          shortDescriptorCopy = true;
          if (!write && copied < take) done += copied;
          result = kIOReturnUnderrun;
        } else if (write)''')
change('  if (result != kIOReturnSuccess && result != kIOReturnNotWritable)\n    transportFailure','  if (result != kIOReturnSuccess && result != kIOReturnNotWritable && !shortDescriptorCopy)\n    transportFailure')
(w/'PongUfsTransport.cpp').write_text(s)
(w/'04-ufs-descriptor-underrun.patch').write_text(''.join(difflib.unified_diff(orig.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel)))
