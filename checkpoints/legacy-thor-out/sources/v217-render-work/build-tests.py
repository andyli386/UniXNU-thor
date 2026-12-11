from pathlib import Path
p=Path('../v215-stability-work/test-exec.c').read_text()
p=p.replace('int copy_error, path_error;', 'int copy_error, path_error, calls, fail_call;')
p=p.replace('if (copy_error) return copy_error;', '++calls;\n    if (copy_error || calls==fail_call) return copy_error?copy_error:7;')
p=p.replace('copy_error=path_error=0;', 'copy_error=path_error=calls=fail_call=0;')
a=p.index('int main(void) {')
p=p[:a]+'''static void two(int ptr) {
    size_t a=i.ip_argspace,s=i.ip_strspace,c=i.ip_envc;
    char *p=i.ip_strendp;
    assert(thor_backboard_display_exec(&i,ptr)==0);
    assert(thor_metal_pool_tried==1 && !strcmp(p,metal) && !strcmp(p+sizeof(metal),key));
    assert(a-i.ip_argspace==sizeof(metal)+sizeof(key)+2*(size_t)ptr &&
           s-i.ip_strspace==sizeof(metal)+sizeof(key));
    assert(i.ip_envc==c+2 && i.ip_strendp==p+sizeof(metal)+sizeof(key));
    tests++;
}
'''+p[a:]
p=p.replace('setup(false,true,0,NULL);check(metal,0,ptr,1);','''setup(false,true,0,NULL);two(ptr);
        setup(false,true,0,"PATH=/bin");two(ptr);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS_LONG=1");two(ptr);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=0");check(metal,0,ptr,1);
        setup(false,true,0,"CA_DISABLE_ASYNCHRONOUS=1");check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+sizeof(key)+3*ptr;two(ptr);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+sizeof(key)+3*ptr-1;check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal)+sizeof(key)-1;check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_strspace=sizeof(metal)+sizeof(key);two(ptr);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+2*ptr;check(metal,0,ptr,1);
        setup(false,true,0,NULL);i.ip_argspace=sizeof(metal)+2*ptr-1;check(NULL,0,ptr,0);
        setup(false,true,0,NULL);fail_call=1;check(NULL,7,ptr,1);
        setup(false,true,0,NULL);fail_call=2;check(metal,7,ptr,1);
        setup(false,true,0,NULL);i.ip_vp="/tmp/backboardd";check(NULL,0,ptr,0);
        setup(false,true,0,NULL);i.ip_vp=NULL;check(NULL,0,ptr,0);
        setup(false,true,0,NULL);i.ip_ndp=NULL;check(NULL,0,ptr,0);
        setup(false,true,0,NULL);memcpy(i.ip_strendp,"BAD",3);i.ip_strendp+=3;check(NULL,0,ptr,0);''')
Path('test-exec.c').write_text(p)
