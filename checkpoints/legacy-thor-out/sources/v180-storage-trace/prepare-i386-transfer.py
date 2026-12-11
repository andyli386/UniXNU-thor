from pathlib import Path
import gzip,hashlib,json,os

out=Path(__file__).resolve().parent
assert (out/'build-v180.status').read_text().strip()=='0'
assert (out/'pack.ready').is_file()
assert (out/'kernel/verified.ready').is_file()
image=out/'boot-thor-unixnu-v180-storage-trace.img'
transfer=out/'transfer-i386'
transfer.mkdir(exist_ok=True)
packed=transfer/(image.name+'.gz')
temporary=packed.with_suffix('.gz.part')
raw=hashlib.sha256()
with image.open('rb') as source,temporary.open('wb') as dest:
    with gzip.GzipFile(filename='',fileobj=dest,mode='wb',compresslevel=1,mtime=0) as stream:
        for block in iter(lambda:source.read(1024*1024),b''):
            raw.update(block)
            stream.write(block)
    dest.flush()
    os.fsync(dest.fileno())
temporary.replace(packed)
compressed=hashlib.sha256()
chunks=[]
chunk_bytes=512*1024
with packed.open('rb') as source:
    for index,block in enumerate(iter(lambda:source.read(chunk_bytes),b'')):
        compressed.update(block)
        chunks.append({'index':index,'bytes':len(block),'sha256':hashlib.sha256(block).hexdigest()})
metadata={'image_name':image.name,'image_bytes':image.stat().st_size,
          'image_sha256':raw.hexdigest(),'compressed_path':str(packed),
          'compressed_bytes':packed.stat().st_size,'compressed_sha256':compressed.hexdigest(),
          'chunk_bytes':chunk_bytes,'chunks':chunks}
(transfer/'manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
print(json.dumps(metadata))
