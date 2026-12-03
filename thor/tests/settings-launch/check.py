"""Exercise the Settings launch-list cursor from a prepared XNU tree on the host."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

source = (Path(sys.argv[1]) / "bsd/kern/kern_exec.c").read_text()
start = source.index("static const char settings_library[] =")
source = source[start:source.index("#endif", start)]
size = re.search(r"const size_t settings_env_size = [^;]+;", source).group()
guard = re.search(r"if \(any && (settings_env_size <= size &&.*?2 \* sizeof\(uint64_t\)) &&\s*__atomic", source, re.S).group(1)
code = source[source.index("env[used++]"):source.index("printf(")]
program = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>
struct budget { size_t ip_argspace, ip_strspace; };
static int check(size_t size, size_t arg, size_t str, int add_next, const char *want) {
    const char settings_library[] = "settings";
    char env[32] = "ui";
    size_t used = strlen(env);
    struct budget limits = {arg, str};
    const struct budget *imgp = &limits;
    SIZE_EXPR
    if (GUARD) { APPEND }
    const char next[] = "sample";
    if (add_next && used + 1 + sizeof(next) <= size) {
        env[used++] = ':';
        memcpy(env + used, next, sizeof(next)); used += sizeof(next) - 1;
    }
    int mismatch = used != strlen(env) || strcmp(env, want);
    if (mismatch) fprintf(stderr, "cap=%zu arg=%zu str=%zu next=%d want=%s got=%s cursor=%zu\n",
                          size,arg,str,add_next,want,env,used);
    return mismatch != 0;
}
int main(void) {
    int errors = 0;
    errors += check(32,64,64,1,"ui:settings:sample");
    errors += check(32,64,64,0,"ui:settings");
    errors += check(sizeof("ui:settings"),64,64,1,"ui:settings");
    errors += check(sizeof("ui:settings")-1,64,64,1,"ui:sample");
    errors += check(sizeof("ui:settings:sample"),64,64,1,"ui:settings:sample");
    errors += check(sizeof("ui:settings:sample")-1,64,64,1,"ui:settings");
    errors += check(32,sizeof("ui:settings")+16,64,0,"ui:settings");
    errors += check(32,sizeof("ui:settings")+15,64,0,"ui");
    errors += check(32,64,sizeof("ui:settings")+15,0,"ui");
    printf("%d of 9 launch-list cases passed\n",9-errors);
    return errors != 0;
}
""".replace("SIZE_EXPR", size).replace("GUARD", guard).replace("APPEND", code)
with tempfile.TemporaryDirectory() as d:
    output = Path(d) / "check"
    subprocess.run(["xcrun", "clang", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-x", "c", "-", "-o", str(output)],
                   input=program, text=True, check=True)
    sys.exit(subprocess.run([output]).returncode)
