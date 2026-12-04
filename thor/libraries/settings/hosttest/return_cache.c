#include "return_store225.h"
#include <assert.h>
#include <stdlib.h>
int main(void)
{
    char cwd[] = "/tmp/thor-return-cache.XXXXXX";
    assert(mkdtemp(cwd) && chdir(cwd) == 0);
    const char *boot = "00000000-0000-4000-8000-000000000001";
    const char *cache = "com.apple.Preferences";
    const char *journal = "com.apple.Preferences/ThorSettingsReturn-v225.bin";
    int fd = thor_return_open(cache, boot);
    assert(fd >= 0 && thor_stall_write(fd, "first\n", 6));
    assert(thor_return_open(cache, boot) < 0);
    close(fd);
    fd = thor_return_open(cache, boot);
    assert(fd >= 0 && thor_stall_write(fd, "second\n", 7));
    struct stat st;
    assert(stat(journal, &st) == 0 && st.st_size == 2 * thor_slot_bytes);
    close(fd);
    assert(symlink(cache, "alias") == 0 && thor_return_open("alias", boot) < 0);
    assert(close(creat("file", 0600)) == 0 && thor_return_open("file", boot) < 0);
    assert(unlink("alias") == 0 && unlink("file") == 0 && unlink(journal) == 0 && rmdir(cache) == 0);
    assert(chdir("/") == 0 && rmdir(cwd) == 0);
    puts("Settings cache journal create, exclusive writer, reopen, and invalid paths: passed");
}
