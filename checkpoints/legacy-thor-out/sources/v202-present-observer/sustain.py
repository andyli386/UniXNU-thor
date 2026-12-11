from pathlib import Path
import difflib, shutil
out=Path.cwd()
src=out/'MiniIOMobileFramebuffer.cpp'
v201=out.parent/'v201-desktop-freeze/used-object-tree/.cache/xnu-work'
name='iokit/Kernel/MiniIOMobileFramebuffer.cpp'
orig=(v201/name).read_text()
t=src.read_text()
def replace(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
replace('bool            fThorObserveFrames;', 'bool            fThorObserveFrames;\n\tuint64_t        fThorLastCpuFrameReceipt;')
replace('fThorObserveFrames = fThorRetainedCadence || (nativeThorWorkspace && frameLog);',
 'fThorObserveFrames = fThorRetainedCadence || (nativeThorWorkspace && frameLog);\n\tfThorLastCpuFrameReceipt = 0;')
replace('const bool cadenceReceipt = sampleFrame && (fThorRetainedCadence || nativeCpuSample)',
'''const bool recentFrameTouch = sampledTouch && sampledTouch <= drawn && micros(drawn - sampledTouch) <= 90000;
	const bool budgetedReceipt = sampleFrame && (fThorRetainedCadence || nativeCpuSample)''')
replace('''(traceWindow || (sampledTouch && sampledTouch <= drawn &&
	        micros(drawn - sampledTouch) <= 90000))''','(traceWindow || recentFrameTouch)')
replace('// The full-screen 1:1 copy preserves RGB and only sets the alpha byte.',
'''// Retain content evidence on long swipe runs after the boot's detailed budget.
	// One presenter owns the timestamp under fLock. Idle and inexact frames
	// neither reserve a slot nor generate a sparse receipt.
	const bool sparseCpuReceipt = !fThorRetainedCadence && !budgetedReceipt && !traceWindow &&
	    sampleFrame && nativeCpuSample && desktop && !gpuFrame && recentFrameTouch &&
	    __atomic_load_n(&gCadenceFrameReceipts, __ATOMIC_RELAXED) >= traceLimit &&
	    (!fThorLastCpuFrameReceipt || (drawn >= fThorLastCpuFrameReceipt &&
	        micros(drawn - fThorLastCpuFrameReceipt) >= 1000000));
	// The full-screen 1:1 copy preserves RGB and only sets the alpha byte.''')
replace('const bool exactNativeSample = cadenceReceipt && fThorNativeCpuCopy',
'const bool exactNativeSample = (budgetedReceipt || sparseCpuReceipt) && fThorNativeCpuCopy')
replace('const uint32_t sampleWidth = fPanelWidth, sampleHeight = fPanelHeight;',
'''const bool cadenceReceipt = budgetedReceipt || (sparseCpuReceipt && exactNativeSample);
	if (!fThorRetainedCadence && nativeCpuSample && cadenceReceipt) {
		fThorLastCpuFrameReceipt = drawn;
	}
	const uint32_t sampleWidth = fPanelWidth, sampleHeight = fPanelHeight;''')
src.write_text(t)
patch='0001-observe-native-presenter-independently.patch'
shutil.copyfile(patch,'intermediate-ce2a011a.patch')
Path(patch).write_text(''.join(difflib.unified_diff(orig.splitlines(keepends=True),t.splitlines(keepends=True),'a/'+name,'b/'+name)))
