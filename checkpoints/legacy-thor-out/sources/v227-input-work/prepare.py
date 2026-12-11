from pathlib import Path
import difflib
w=Path(__file__).resolve().parent
rel=Path("device/drivers/ArmCpu/PongCpuPolicy.h")
base=(w.parent/"v226-unified"/rel).read_text()
def change(src,a,b):
    assert src.count(a)==1,a
    return src.replace(a,b)
s=change(base,"unsigned count=0,fast=0,load[3]{},initial[3]{},peak[3]{},cap[3]{};","""unsigned count=0,fast=0,load[3]{},initial[3]{},peak[3]{},cap[3]{};
    unsigned pending[3]{},equal[3]{},below[3]{},rawXo[3]{},requestKHz[3]{};""")
s=change(s,"static void worker(void *,wait_result_t)","""// Only classify MMIO values the demand governor has already read.
static void observeLimit(InputSample &s,unsigned index,unsigned limit,unsigned hw,unsigned khz)
{
    if (!(limit & 4)) return;
    ++s.pending[index];
    if (hw && khz) {
        if (hw == khz) ++s.equal[index];
        if (hw < khz) ++s.below[index];
    }
    s.rawXo[index] = hw / 19200u;
    s.requestKHz[index] = khz;
}
static void reportLimit(const InputSample &s)
{
    if (!(s.pending[0] || s.pending[1] || s.pending[2])) return;
    IOLog("THOR CPU LIMIT V227: touch_us=%llu n=%u pending=%u/%u/%u equal=%u/%u/%u "
          "below=%u/%u/%u last_xo=%u/%u/%u last_request_khz=%u/%u/%u\\n",
          (unsigned long long)micros(s.touch),s.count,s.pending[0],s.pending[1],s.pending[2],
          s.equal[0],s.equal[1],s.equal[2],s.below[0],s.below[1],s.below[2],
          s.rawXo[0],s.rawXo[1],s.rawXo[2],s.requestKHz[0],s.requestKHz[1],s.requestKHz[2]);
}
static void worker(void *,wait_result_t)""")
s=change(s,"reportInputSample(inputSample);++inputReports;inputSample=InputSample{};","""reportInputSample(inputSample);
            if (inputReports < 8 || (inputReports % 8) == 0) reportLimit(inputSample);
            ++inputReports;inputSample=InputSample{};""")
s=change(s,"                if(hardware && hardware<cap)cap=hardware;","""                if (inputSample.count)
                    observeLimit(inputSample,unsigned(&d-domains),limit,hardware,d.khz[current]);
                if(hardware && hardware<cap)cap=hardware;""")
(w/rel).write_text(s)
(w/"cpu-limit-receipt.patch").write_text(''.join(difflib.unified_diff(base.splitlines(True),s.splitlines(True),"a/"+str(rel),"b/"+str(rel))))
