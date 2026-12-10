from pathlib import Path
import argparse,hashlib,json,zipfile,shutil,copy
LIMIT=45*1048576
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def move(z,i,dst,name):
 meta=copy.copy(i);meta.filename=meta.orig_filename=name
 with z.open(i) as f,dst.open(meta,'w') as g:shutil.copyfileobj(f,g,1048576)
def derive(full,out):
 o=[dict(kind='full_character_revision',name=full.name)]
 with zipfile.ZipFile(full) as z:
  assert z.testzip() is None
  indexes=json.loads(z.read('replacement-map.json'))
  expected={j['new_path']:j['new_sha256'] for j in indexes}
  boards=[i for i in z.infolist() if i.filename.startswith('04_assets/characters/') and i.filename.endswith('_v02.png')]
  assert len(boards)==len(expected)==178
  for i in boards:assert hashlib.sha256(z.read(i)).hexdigest()==expected[i.filename]
  for kind,n in [('catalog','gaikou_catalog_v02.xlsx'),('handbook','gaikou_handbook_v02.pptx')]:
   with z.open(n) as a,(out/n).open('wb') as b:shutil.copyfileobj(a,b,1048576)
   o.append(dict(kind=kind,name=n))
  pairs={}
  for i in sorted(boards,key=lambda i:i.filename):
   k=Path(i.filename).name.split('_')[2];pairs.setdefault(k,[]).append(i)
  assert len(pairs)==89 and all(len(v)==2 for v in pairs.values())
  parts=[];seg=[];size=0
  for pair in pairs.values():
   s=sum(i.file_size+2*len(i.filename.encode())+300 for i in pair)
   if size+s>=LIMIT and seg:parts.append(seg);seg=[];size=0
   seg.extend(pair);size+=s
  if seg:parts.append(seg)
  for x,seg in enumerate(parts,1):
   n=f'gaikou_characters_v02_{x:02d}.zip'
   with zipfile.ZipFile(out/n,'w',zipfile.ZIP_STORED) as d:
    for i in seg:move(z,i,d,i.filename.removeprefix('04_assets/'))
   assert (out/n).stat().st_size<=LIMIT
   o.append(dict(kind='split_characters',name=n,png=len(seg)))
 assert sum(p.get('png',0) for p in o)==178
 for p in o:p.update(cloud_name=p['name'],bytes=(out/p['name']).stat().st_size,sha256=sha(out/p['name']))
 return o
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--archive',type=Path,required=True);a.add_argument('--out',type=Path,required=True);a.add_argument('--expect',type=Path);u=a.parse_args()
 result=derive(u.archive,u.out)
 if u.expect:
  expected=json.loads(u.expect.read_text());assert len(result)==len(expected)
  for p,q in zip(result,expected):assert all(p[k]==q[k] for k in ('kind','name','bytes','sha256'))
 print('Verified',len(result),'archives and documents')
