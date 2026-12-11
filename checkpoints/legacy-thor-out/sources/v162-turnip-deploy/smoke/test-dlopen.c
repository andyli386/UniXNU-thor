#include <dlfcn.h>
#include <stdio.h>
int main(int argc, char **argv)
{
    if (argc != 2) return 1;
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!library) { fprintf(stderr, "%s\n", dlerror()); return 2; }
    int (*marker)(void) = (int (*)(void))dlsym(library, "test_turnip_marker");
    Dl_info image;
    if (!marker || !dladdr((void *)marker, &image)) return 3;
    printf("%d %s\n", marker(), image.dli_fname);
    return 0;
}
