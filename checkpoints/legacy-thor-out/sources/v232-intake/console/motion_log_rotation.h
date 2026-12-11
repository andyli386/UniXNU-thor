/* v158 appends at most 48 records of at most 447 bytes per process, and
 * stops writing its shared motion file at 128 KiB. Make room for both the
 * SpringBoard and Preferences writers before UIApplicationMain starts. */
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

static int
motion_log_valid(const struct stat *st, uid_t owner)
{
    return S_ISREG(st->st_mode) && (st->st_mode & 07777) == 0600 &&
        st->st_uid == owner && st->st_nlink == 1;
}

static void
motion_prepare_receipt_log(const char *directory, uid_t owner)
{
    const int saved_errno = errno;
    const off_t reserve = 2 * 48 * 448;
    char current[PATH_MAX], previous[PATH_MAX], empty[PATH_MAX];
    int existing = -1, replacement = -1;
    int remove_empty = 0;
    struct stat live, path, old;
    if (snprintf(current, sizeof(current), "%s/PongMotion-v147.txt", directory) >= (int)sizeof(current) ||
        snprintf(previous, sizeof(previous), "%s/PongMotion-v147.previous.txt", directory) >= (int)sizeof(previous) ||
        snprintf(empty, sizeof(empty), "%s/.PongMotion-v203.XXXXXX", directory) >= (int)sizeof(empty))
        goto done;

    existing = open(current, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC);
    if (existing < 0 || fstat(existing, &live) || !motion_log_valid(&live, owner) ||
        live.st_size <= 128 * 1024 - reserve ||
        flock(existing, LOCK_EX | LOCK_NB) || lstat(current, &path) ||
        path.st_ino != live.st_ino || path.st_dev != live.st_dev)
        goto done;
    if (lstat(previous, &old) == 0) {
        if (!motion_log_valid(&old, owner)) goto done;
    } else if (errno != ENOENT) goto done;

    replacement = mkstemp(empty);
    if (replacement < 0) goto done;
    remove_empty = 1;
    if ((geteuid() != owner && fchown(replacement, owner, live.st_gid)) ||
        fchmod(replacement, 0600) || fstat(replacement, &path) ||
        !motion_log_valid(&path, owner))
        goto done;
    /* Both writers can append without taking our lock. Swap the two
     * inodes so they always see an existing owner-501 file. Outstanding
     * descriptors for the old inode follow it to the previous path. */
    if (renamex_np(empty, current, RENAME_SWAP) != 0) goto done;
    remove_empty = 0;
    if (rename(empty, previous) != 0) {
        /* Preserve both inodes if archiving fails, including any append
         * since the exchange. The old file still has its temporary name. */
        goto done;
    }

done:
    if (remove_empty) (void)unlink(empty);
    if (replacement >= 0) (void)close(replacement);
    if (existing >= 0) (void)close(existing);
    errno = saved_errno;
}
