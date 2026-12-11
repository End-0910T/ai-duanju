from pathlib import Path
from contextlib import nullcontext
import argparse,hashlib,json,zipfile,copy,shutil
LIMIT=45*1048576
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
class Sink:
 def __init__(self,f):self.f=f;self.h=hashlib.sha256();self.size=0
 def write(self,b):
  if self.f is not None:self.f.write(b)
  self.h.update(b);self.size+=len(b);return len(b)
 def tell(self):return self.size
 def flush(self):
  if self.f is not None:self.f.flush()
def transfer(z,i,d,n):
 j=copy.copy(i);j.filename=j.orig_filename=n
 with z.open(i) as f,d.open(j,'w') as g:shutil.copyfileobj(f,g,1048576)
def derive(archive,out,hash_only=False):
 outputs=[dict(kind='full_project',name=archive.name,cloud_name=archive.name,bytes=archive.stat().st_size,sha256=sha(archive))]
 def pack(kind, name, members, png=None):
  with ((out/name).open('wb') if not hash_only else nullcontext(None)) as f:
   s=Sink(f)
   with zipfile.ZipFile(s,'w',zipfile.ZIP_STORED) as d:
    for i,n in members:transfer(z,i,d,n)
  rec=dict(kind=kind,name=name,cloud_name=name,bytes=s.size,sha256=s.h.hexdigest())
  if png is not None:rec['png']=png;assert s.size<=LIMIT
  assert s.size<2*1024**3;outputs.append(rec)
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  c=json.loads(z.read('project-config.json'));assert c['episodes']==80 and c['raw_scene_headers']==112
  assert json.loads(z.read('05_review/asset-audit.json'))['accepted']==c['planned_images']
  p=[i for i in z.infolist() if i.filename.startswith('04_assets/') and i.filename.endswith('.png')]
  assert len(p)==len({i.filename for i in p})==c['planned_images']
  mapping={x['output_path']:x['sha256'] for x in json.loads(z.read('02_tables/delivery-index.json'))}
  assert set(mapping)=={i.filename for i in p}
  for i in p:assert hashlib.sha256(z.read(i)).hexdigest()==mapping[i.filename],i.filename
  p.sort(key=lambda i:i.filename)
  pack('all_png','huangnian_all_png_20261211.zip',[(i,i.filename.removeprefix('04_assets/')) for i in p])
  x,=[i for i in z.infolist() if i.filename.startswith('06_delivery/') and i.filename.endswith('.xlsx')]
  n='huangnian_catalog_20261211.xlsx'
  with ((out/n).open('wb') if not hash_only else nullcontext(None)) as f:
   s=Sink(f)
   with z.open(x) as a:shutil.copyfileobj(a,s,1048576)
  outputs.append(dict(kind='catalog',name=n,cloud_name=n,bytes=s.size,sha256=s.h.hexdigest()))
  d=[(i,i.filename.removeprefix('06_delivery/')) for i in z.infolist() if i.filename.startswith('06_delivery/') and not i.filename.endswith('.xlsx')]
  pack('review','huangnian_review_20261211.zip',d)
  for cat in ('characters','scenes','props','vfx'):
   groups={}
   for i in p:
    if i.filename.split('/')[1]!=cat:continue
    f=Path(i.filename).name.split('_')
    k='_'.join(f[:3] if cat=='characters' else f[:1]);groups.setdefault(k,[]).append(i)
   parts=[];page=[];used=0
   for g in groups.values():
    budget=sum(i.file_size+2*len(i.filename.encode())+400 for i in g);assert budget<LIMIT
    if used+budget>LIMIT and page:parts.append(page);page=[];used=0
    page.extend(g);used+=budget
   if page:parts.append(page)
   for k,page in enumerate(parts,1):
    pack('split_'+cat,f'huangnian_{cat}_{k:02d}_20261211.zip',[(i,i.filename.removeprefix('04_assets/')) for i in page],len(page))
 assert sum(a.get('png',0) for a in outputs)==c['planned_images']
 return outputs
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--expect',type=Path)
 a=p.parse_args();x=derive(a.archive,a.out)
 if a.expect:
  h=json.loads(a.expect.read_text());assert len(x)==len(h)
  assert all(all(o[k]==e[k] for k in ('name','bytes','sha256','kind')) for o,e in zip(x,h))
 print('VERIFIED',len(x))
