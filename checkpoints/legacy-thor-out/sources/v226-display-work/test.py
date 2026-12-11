from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
s=(p/'MiniIOMobileFramebuffer.cpp').read_text()
native=s[s.index('static inline void\ndrawThorNativeRow'):s.index('\n#endif',s.index('static inline void\ndrawThorNativeRow'))]
a=s.index('static constexpr int32_t kHelperRowGrain');b=s.index('/* Called under fLock',a)
methods=s[a:b]
a=s.index('\tfHelperJob = &job;');b=s.index('\n#if XNU_PONG_ADRENO_PLATFORM\n\tthorPresentStage(ThorPresentPhase::Compose);',a)
show=s[a:b]
base=(p/'test.in.cpp').read_text().replace('NATIVE_ROW',native).replace('METHODS',methods).replace('CLOSE_JOB',show)
(p/'test.cpp').write_text(base)
for name,flags in [('normal',['-O2']),('asan',['-O1','-fsanitize=address,undefined'])]:
 exe=p/('test-'+name);subprocess.run(['clang++','-std=c++17','-Werror','-Wall','-Wextra','-pthread',*flags,str(p/'test.cpp'),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
