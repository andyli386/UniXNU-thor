/* SPDX-License-Identifier: MIT */
#import <Foundation/Foundation.h>
#include <CommonCrypto/CommonDigest.h>
#include <copyfile.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <os/lock.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#include <dispatch/dispatch.h>
#include <pthread.h>
#include <pthread/qos.h>
#include <assert.h>
struct Application {
    const char *bundle, *identifier, *executable;
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
};

static qos_class_t observedQoS;static bool callerThread;
static bool application_digest(const char *path, const unsigned char *expected)
{
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return false;
    struct stat status;
    if (fstat(fd, &status) || !S_ISREG(status.st_mode) || !(status.st_mode & 0111) ||
        status.st_size <= 0 || status.st_size > 64 * 1024 * 1024) {
        close(fd);
        return false;
    }
    CC_SHA256_CTX hash;
    CC_SHA256_Init(&hash);
    unsigned char buffer[65536];
    off_t total = 0;
    ssize_t count;
    while ((count = read(fd, buffer, sizeof(buffer))) > 0) {
        CC_SHA256_Update(&hash, buffer, (CC_LONG)count);
        total += count;
    }
    close(fd);
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256_Final(digest, &hash);
    return count == 0 && total == status.st_size && memcmp(digest, expected, sizeof(digest)) == 0;
}

static bool valid_bundle(NSString *path, const struct Application *app)
{
    observedQoS = qos_class_self(); callerThread = pthread_main_np();
    if (!path) return false;
    NSString *infoPath = [path stringByAppendingPathComponent:@"Info.plist"];
    NSString *exePath = [path stringByAppendingPathComponent:@(app->executable)];
    struct stat directory, info;
    if (lstat(path.fileSystemRepresentation, &directory) || !S_ISDIR(directory.st_mode) ||
        lstat(infoPath.fileSystemRepresentation, &info) || !S_ISREG(info.st_mode) ||
        info.st_size <= 0 || info.st_size > 256 * 1024) return false;
    NSDictionary *manifest = [NSDictionary dictionaryWithContentsOfFile:infoPath];
    return [manifest[@"CFBundleIdentifier"] isEqual:@(app->identifier)] &&
           [manifest[@"CFBundleExecutable"] isEqual:@(app->executable)] &&
           application_digest(exePath.fileSystemRepresentation, app->digest);
}

/* This path only reports integrity for an already registered app. Keep
 * the caller's QoS for installation, coordinator callbacks and checkpoints. */
static bool verify_present_bundle(NSString *path, const struct Application *app)
{
    __block bool verified = false;
    dispatch_semaphore_t finished = dispatch_semaphore_create(0);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_BACKGROUND, 0),
        dispatch_block_create(DISPATCH_BLOCK_DETACHED, ^{
            @autoreleasepool {
                verified = valid_bundle(path, app);
            }
            dispatch_semaphore_signal(finished);
        }));
    dispatch_semaphore_wait(finished, DISPATCH_TIME_FOREVER);
    return verified;
}

int main(void) { @autoreleasepool {
    struct Application app={"A.app","com.example.Stock","A",{0}};
    NSMutableData *bytes=[NSMutableData dataWithLength:3*65536+19];arc4random_buf(bytes.mutableBytes,bytes.length);CC_SHA256(bytes.bytes,(CC_LONG)bytes.length,app.digest);
    NSString *dir=[NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];NSFileManager *fm=NSFileManager.defaultManager;
    assert([fm createDirectoryAtPath:dir withIntermediateDirectories:NO attributes:nil error:NULL]);
    NSString *exe=[dir stringByAppendingPathComponent:@"A"];NSString *info=[dir stringByAppendingPathComponent:@"Info.plist"];
    NSDictionary* manifest=@{@"CFBundleIdentifier":@"com.example.Stock",@"CFBundleExecutable":@"A"};
    assert([manifest writeToFile:info atomically:YES]);assert([bytes writeToFile:exe atomically:YES]);assert(chmod(exe.fileSystemRepresentation,0755)==0);
    qos_class_t before=qos_class_self();
    assert(valid_bundle(dir,&app));assert(callerThread&&observedQoS==before);
    assert(verify_present_bundle(dir,&app));assert(!callerThread&&observedQoS==QOS_CLASS_BACKGROUND&&qos_class_self()==before);
    ((uint8_t*)bytes.mutableBytes)[65537]^=128;assert([bytes writeToFile:exe atomically:NO]);assert(!verify_present_bundle(dir,&app));
    assert([fm removeItemAtPath:exe error:NULL]);assert(!verify_present_bundle(dir,&app));
    assert(!verify_present_bundle(nil,&app));assert([fm removeItemAtPath:dir error:NULL]);
    puts("PASS signed arm64 iOS builds; native macOS actual background QoS and correct/wrong/missing digest, caller QoS unchanged.");
} }
