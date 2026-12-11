from pathlib import Path
import difflib,hashlib
p=Path(__file__).resolve().parent
f=Path('verify-channel-receipt.py')
before=(p.parent/'v222-unified'/f).read_text()
s=before
def edit(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
edit('    query_status=None','    query_status=None\n    directory=None\n    directory_at=None')
mark="        if line.startswith('THOR QMI V222: '):"
edit(mark,'''        if line.startswith('THOR QRTR V223: '):
            if directory is not None or query is None or end or head or intent_head or request_head:
                raise ValueError("out-of-order post-QMI directory receipt")
            directory=parse(line.removeprefix('THOR QRTR V223: '),'response grants announcements'.split())
            directory_at=at
            continue
'''+mark)
edit('            max_frames=72','            max_frames=max(max_frames,72)')
edit('intent>5:', 'intent>13:')
edit("not 3<=row['intent']<=5:", "not 3<=row['intent']<=13:")
edit('            max_frames=max(max_frames,70)',"            max_frames=max(max_frames,136 if row['intent']>5 else 70)")
mark="    def report(status,established=False,closed=False):"
edit(mark,'''    if max(extra,default=0)>5 and directory is None:
        raise ValueError("extended service list without directory receipt")
'''+mark)
edit("                detail['qmi']=dict(query,status=query_status)", "                detail['qmi']=dict(query,status=query_status)\n                if directory is not None:\n                    detail['post_qmi_directory']=directory")
mark='                if (intent!=active_intent+1 or'
edit(mark,'''                response=directory['response'] if directory else 0
                after_reply=sent and query and response and response==query['response_intent']
                if intent>5 and (not after_reply or intent>response+8):
                    raise ValueError('unproven directory extent')
                via_response=after_reply and active_intent==response
'''+mark)
edit("not previous_rx.done or not previous_summary or not previous_summary['valid_server'] or","not previous_rx.done or not previous_summary or not (previous_summary['valid_server'] or via_response) or")
mark='    if ack and tail<openend or ca and tail<closeend:'
edit(mark,'''    if directory is not None:
        response=query['response_intent']
        after=[r for i,r in extra.items() if response and i>response]
        if (directory_at<query_at or directory_at>end['at_us'] or directory['response']!=response or
            directory['grants']!=len(after) or len(after)>8 or
            directory['announcements']!=sum(r['valid_server'] for r in after)):
            raise ValueError("post-QMI directory counters/route/time inconsistent")
'''+mark)
(p/f).write_text(s)
patch=p/'0002-post-reply-directory-receipts.patch'
patch.write_text(''.join(difflib.unified_diff(before.splitlines(True),s.splitlines(True),'a/'+str(f),'b/'+str(f))))
print(hashlib.sha256(patch.read_bytes()).hexdigest())
