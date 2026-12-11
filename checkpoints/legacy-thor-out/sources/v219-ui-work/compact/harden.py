from pathlib import Path
f=Path("candidate/swipe_stack.h")
s=f.read_text()
a='            (void)thread_info(threads[i], THREAD_IDENTIFIER_INFO, (thread_info_t)&id, &count);'
b='''            kern_return_t id_kr=thread_info(threads[i],THREAD_IDENTIFIER_INFO,(thread_info_t)&id,&count);
            const bool valid_id=id_kr==KERN_SUCCESS && count==THREAD_IDENTIFIER_INFO_COUNT && id.thread_id;'''
assert s.count(a)==1 and s.count('threads[i]==receipt->port && id.thread_id')==1
f.write_text(s.replace(a,b).replace('threads[i]==receipt->port && id.thread_id','threads[i]==receipt->port && valid_id'))
