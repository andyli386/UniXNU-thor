from pathlib import Path
import shutil,sys
work=Path(__file__).resolve().parent
src=work.parent/'v210-app-stall'
dest=Path(sys.argv[1])
for name in ('capture-readonly.sh','read-stall-events.py','freeze-evidence.py'):
    shutil.copy2(src/name,dest/name)
shutil.copy2(work/'history.py',dest/'history.py')
def replace(text,old,new):
    if text.count(old)!=1:
        raise ValueError('source mismatch: '+old[:100])
    return text.replace(old,new)
text=(src/'app_diagnostics.py').read_text()
text=replace(text,'            belongs=False\n            if boot:', '            contains=[]\n            if boot:')
text=replace(text,'                belongs=boot.bytes in hdr or boot.bytes_le in hdr','                contains=[str(b).upper() for b in boot if b.bytes in hdr or b.bytes_le in hdr]\n            belongs=bool(contains)')
text=replace(text,'matching_header=belongs','matching_header=belongs, matching_uuids=contains')
(dest/'app_diagnostics.py').write_text(text)
text=(src/'capture-reconnect.py').read_text()
text=replace(text,"            names,index=helper['selected_files'](volume,container,boot)","""            history=runpy.run_path(str(Path(__file__).resolve().with_name('history.py')))
            session_info=history['inventory'](Path.cwd(),data_manifest['files'])
            save_json('console-history.json',session_info)
            import uuid
            relevant=set(session_info['candidates']) | set(session_info['trace_only_candidates'])
            if boot: relevant.add(str(boot).upper())
            else: relevant.update(session_info['latest'].values())
            names,index=helper['selected_files'](volume,container,tuple(uuid.UUID(x) for x in sorted(relevant)))""")
(dest/'capture-reconnect.py').write_text(text)
