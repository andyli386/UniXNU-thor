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
