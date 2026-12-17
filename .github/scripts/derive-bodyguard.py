"""Reproduce the verified download ZIPs deterministically on the GitHub runner."""
from pathlib import Path
from collections import defaultdict
import argparse,copy,hashlib,json,shutil,zipfile

LIMIT=45*1024*1024
SUFFIX='20261217'
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

class HashStream:
    def __init__(self,out=None):
        self.digest=hashlib.sha256()
        self.size=0
        self.out=out
    def write(self,b):
        self.digest.update(b)
        self.size+=len(b)
        if self.out is not None:self.out.write(b)
        return len(b)
    def tell(self):return self.size
    def flush(self):
        if self.out is not None:self.out.flush()

def derive(archive,out,write=True):
    out.mkdir(parents=True,exist_ok=True)
    records=[]
    def locate(kind,name):
        a=dict(kind=kind,name=name,cloud_name=name)
        records.append(a)
        return a
    def write_child(kind,name,infos=None,raw=None):
        item=locate(kind,name)
        path=out/name
        f=path.open('wb') if write else None
        sink=HashStream(f)
        try:
            if raw is not None:
                with z.open(raw) as original:shutil.copyfileobj(original,sink,1024*1024)
            else:
                with zipfile.ZipFile(sink,'w',zipfile.ZIP_STORED) as dest:
                    for info,filename in infos:
                        entry=copy.copy(info)
                        entry.filename=entry.orig_filename=filename
                        with z.open(info) as reader,dest.open(entry,'w') as writer:
                            shutil.copyfileobj(reader,writer,1024*1024)
                if kind.startswith('split'):
                    assert sink.size<=LIMIT,name
                    item['images']=len(infos)
            item.update(bytes=sink.size,sha256=sink.digest.hexdigest())
        finally:
            if f is not None:f.close()
        if write:
            with zipfile.ZipFile(path) as child:assert child.testzip() is None
    item=locate('full_project',archive.name)
    item.update(bytes=archive.stat().st_size,sha256=sha(archive))
    assert item['bytes']<2**31
    with zipfile.ZipFile(archive) as z:
        config=json.loads(z.read('project-config.json'))
        mapping={x['path']:x['sha256'] for x in json.loads(z.read('02_tables/delivery-index.json'))}
        p=sorted((x for x in z.infolist() if x.filename.startswith('04_assets/') and x.filename.endswith('.png')),key=lambda x:x.filename)
        assert len(p)==len(mapping)==config['planned_images']
        assert set(mapping)=={i.filename for i in p}
        for info in p:
            with z.open(info) as f:assert hashlib.file_digest(f,'sha256').hexdigest()==mapping[info.filename]
        png=[(i,i.filename.removeprefix('04_assets/')) for i in p]
        write_child('all_png',f'bodyguard_all_png_{SUFFIX}.zip',png)
        workbook,=[i for i in z.infolist() if i.filename.startswith('06_delivery/') and i.filename.endswith('.xlsx')]
        write_child('catalog',f'bodyguard_catalog_{SUFFIX}.xlsx',raw=workbook)
        review=[(i,i.filename.removeprefix('06_delivery/')) for i in z.infolist() if i.filename.startswith('06_delivery/') and not i.filename.endswith('.xlsx')]
        write_child('review',f'bodyguard_review_{SUFFIX}.zip',review)
        for category in ['characters','scenes','props','vfx']:
            groups=defaultdict(list)
            for i,n in png:
                group,base=n.split('/')
                if group!=category:continue
                fields=base.split('_')
                key=tuple(fields[:3] if category=='characters' else fields[:1])
                groups[key].append((i,n))
            pending=[]
            used=0
            part=1
            def flush():
                write_child('split_'+category,f'bodyguard_{category}_{part:02d}_{SUFFIX}.zip',pending)
            for group in groups.values():
                budget=sum(i.file_size+len(n.encode())*2+512 for i,n in group)
                assert budget<LIMIT
                if used+budget>LIMIT and pending:
                    flush()
                    part+=1
                    pending=[]
                    used=0
                pending.extend(group)
                used+=budget
            if pending:flush()
    return records

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--archive',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--expect',required=True,type=Path)
    a=p.parse_args()
    actual=derive(a.archive,a.out)
    expected=[{k:r[k] for k in r if k in ('kind','name','cloud_name','bytes','sha256','images')} for r in json.loads(a.expect.read_text())]
    assert actual==expected
    print('VERIFIED DERIVATIVES',len(actual))
