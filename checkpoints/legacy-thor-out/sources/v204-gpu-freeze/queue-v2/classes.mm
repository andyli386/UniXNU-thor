#import <Foundation/Foundation.h>
#import <objc/runtime.h>
#import <dlfcn.h>
static bool (*owned)(dispatch_queue_t);
int main(){setvbuf(stdout,nullptr,_IONBF,0);@autoreleasepool{
 dispatch_queue_t q=dispatch_queue_create("s",DISPATCH_QUEUE_SERIAL),c=dispatch_queue_create("c",DISPATCH_QUEUE_CONCURRENT),m=dispatch_get_main_queue(),g=dispatch_get_global_queue(0,0);
 owned=(bool(*)(dispatch_queue_t))dlsym(RTLD_DEFAULT,"_dispatch_queue_is_exclusively_owned_by_current_thread_4IOHID");
 for(dispatch_queue_t each in @[q,c,m,g]){auto cl=object_getClass(each);printf("%s%s",object_getClassName(each),": ");for(;cl;cl=class_getSuperclass(cl))printf("%s ",class_getName(cl));puts("");}
 for(dispatch_queue_t each in @[q,c,m,g]){
 printf("declared serial protocol: %s %d\n",object_getClassName(each), [each conformsToProtocol:@protocol(OS_dispatch_queue_serial)]);
 }
}}
