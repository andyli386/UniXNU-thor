
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define THOR_CONSOLE_V172_STAGE_PATH "/private/var/pong/libpong-console-v172.dylib"
#define THOR_SETTINGS_V180_STAGE_PATH "/private/var/pong/libpong-settings-v180.dylib"
struct cn {char *cn_nameptr; size_t cn_namelen;};
struct nd {struct cn ni_cnd;};
struct image_params {struct nd *ip_ndp; void *ip_vp; size_t ip_argspace,ip_strspace;};
static char exec_inject_conf[2048];
static int exec_inject_lock;
static unsigned thor_console_v172_ready,thor_console_v172_tried,thor_settings_v180_ready;
static const char *resolved_path;
static int path_error;
static void lck_mtx_lock(int *p) {(void)p;}
static void lck_mtx_unlock(int *p) {(void)p;}
static int vn_getpath(void *v,char *path,int *capacity) {
 (void)v;
 if(path_error)return path_error;
 size_t size=strlen(resolved_path)+1;
 if(size>(size_t)*capacity)return 34;
 memcpy(path,resolved_path,size);
 *capacity=(int)size;
 return 0;
}
static bool
exec_inject_env(struct image_params *imgp, char *env, size_t size)
{
	char conf[sizeof(exec_inject_conf)];
	const char *name, *p;
	size_t used;
	bool any = false;
	if (imgp->ip_ndp == NULL) return false;
	lck_mtx_lock(&exec_inject_lock);
	strlcpy(conf, exec_inject_conf, sizeof(conf));
	lck_mtx_unlock(&exec_inject_lock);
	p = conf;
	name = imgp->ip_ndp->ni_cnd.cn_nameptr;
	used = strlcpy(env, "DYLD_INSERT_LIBRARIES=", size);
	while (*p != 0) {
		while (*p == ' ' || *p == ';') p++;
		const char *library = p;
		while (*p && *p != ' ' && *p != ';') p++;
		size_t liblen = p - library;
		bool matched = false;
		while (*p == ' ') {
			const char *word = ++p;
			while (*p && *p != ' ' && *p != ';') p++;
			if ((size_t)(p - word) == imgp->ip_ndp->ni_cnd.cn_namelen &&
			    p != word && strncmp(word, name, p - word) == 0) matched = true;
		}
		if (matched && liblen && *library == '/') {
			if (used + (any ? 1 : 0) + liblen >= size) return false;
			if (any) env[used++] = ':';
			memcpy(env + used, library, liblen);
			used += liblen;
			env[used] = 0;
			any = true;
		}
	}
#ifdef THOR_CONSOLE_V172_STAGE_PATH
	static const char target[] = "runningboardd";
	static const char library[] = THOR_CONSOLE_V172_STAGE_PATH;
	if (any && used + 1 + sizeof(library) <= size &&
	    __atomic_load_n(&thor_console_v172_ready, __ATOMIC_ACQUIRE) &&
	    imgp->ip_ndp->ni_cnd.cn_namelen == sizeof(target) - 1 &&
	    !memcmp(name, target, sizeof(target) - 1)) {
		char path[64];
		int path_length = sizeof(path);
		if (imgp->ip_vp && vn_getpath(imgp->ip_vp, path, &path_length) == 0 &&
		    !strcmp(path, "/usr/libexec/runningboardd") &&
		    !__atomic_exchange_n(&thor_console_v172_tried, 1, __ATOMIC_ACQ_REL)) {
			env[used++] = ':';
			memcpy(env + used, library, sizeof(library));
			printf("THOR CONSOLE V172: runningboardd diagnostic armed\n");
		}
	}
#endif
#ifdef THOR_SETTINGS_V180_STAGE_PATH
	static const char settings_process[] = "Preferences";
	static const char settings_library[] = THOR_SETTINGS_V180_STAGE_PATH;
	const size_t settings_env_size = used + 1 + sizeof(settings_library);
	if (any && settings_env_size <= size &&
	    imgp->ip_argspace >= settings_env_size + 2 * sizeof(uint64_t) &&
	    imgp->ip_strspace >= settings_env_size + 2 * sizeof(uint64_t) &&
	    __atomic_load_n(&thor_settings_v180_ready, __ATOMIC_ACQUIRE) &&
	    imgp->ip_ndp->ni_cnd.cn_namelen == sizeof(settings_process) - 1 &&
	    !memcmp(name, settings_process, sizeof(settings_process) - 1)) {
		char path[128];
		int path_length = sizeof(path);
		if (imgp->ip_vp && vn_getpath(imgp->ip_vp, path, &path_length) == 0 &&
		    !strcmp(path, "/Applications/Preferences.app/Preferences")) {
			env[used++] = ':';
			memcpy(env + used, settings_library, sizeof(settings_library));
			printf("THOR SETTINGS V180: Preferences diagnostic armed\n");
		}
	}
#endif
	return any;
}
int main(void) {
 const char *base="/private/var/pong/libpong-ui-v158-frame-cellular.dylib";
 char expected[256],baseline[256];
 snprintf(baseline,sizeof(baseline),"DYLD_INSERT_LIBRARIES=%s",base);
 snprintf(expected,sizeof(expected),"%s:%s",baseline,THOR_SETTINGS_V180_STAGE_PATH);
 char storage[2048];
 struct nd nd={{"Preferences",11}};
 struct image_params img={&nd,(void*)1,4096,4096};
 snprintf(exec_inject_conf,sizeof(exec_inject_conf),"%s Preferences SpringBoard runningboardd",base);
 resolved_path="/Applications/Preferences.app/Preferences";
 thor_settings_v180_ready=1;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,expected)==0);
 const size_t required=strlen(expected)+1;
 memset(storage,0x55,sizeof(storage));
 assert(exec_inject_env(&img,storage,required));
 assert(strcmp(storage,expected)==0 && storage[required]==0x55);
 memset(storage,0x55,sizeof(storage));
 assert(exec_inject_env(&img,storage,required-1));
 assert(strcmp(storage,baseline)==0 && storage[required-1]==0x55);
 img.ip_argspace=required+16-1;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,baseline)==0);
 img.ip_argspace=required+16;
 img.ip_strspace=required+16-1;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,baseline)==0);
 img.ip_strspace=required+16;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,expected)==0);
 thor_settings_v180_ready=0;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,baseline)==0);
 thor_settings_v180_ready=1;
 resolved_path="/tmp/Preferences";
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,baseline)==0);
 resolved_path="/Applications/Preferences.app/Preferences";
 path_error=1;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,baseline)==0);
 path_error=0;
 img.ip_vp=NULL;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,baseline)==0);
 img.ip_vp=(void*)1;
 nd.ni_cnd.cn_nameptr="SpringBoard";nd.ni_cnd.cn_namelen=11;
 assert(exec_inject_env(&img,storage,sizeof(storage)));
 assert(strcmp(storage,baseline)==0);
 img.ip_ndp=NULL;
 assert(!exec_inject_env(&img,storage,sizeof(storage)));
 puts("PASS exact production injection body: Preferences path, ready failure fallback, exact-size and one-byte-short buffers, argument and string capacities, path error, other process, null name data.");
}
