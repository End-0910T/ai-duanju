import argparse,copy,hashlib,json,shutil,zipfile
from pathlib import Path
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def transfer(src,info,dest,name=None):
 ix=copy.copy(info)
 if name:ix.filename=ix.orig_filename=name
 with src.open(info) as a,dest.open(ix,'w') as b:shutil.copyfileobj(a,b,1048576)
def derive(base,overlay,out,records,verify=True):
 out.mkdir(exist_ok=True,parents=True)
 paths={a['kind']:out/a['name'] for a in records}
 assert set(paths)=={'full_project','revised_png','all_images','catalog','review'}
 with zipfile.ZipFile(base) as prev,zipfile.ZipFile(overlay) as patch:
  m=json.loads(patch.read('overlay.json'))
  assert base.stat().st_size==m['base_bytes'] and sha(base)==m['base_sha256']
  op={n.filename:n for n in prev.infolist()}
  ap={n.filename:n for n in patch.infolist() if n.filename!='overlay.json'}
  variant=m['replacements'];new_images=set(m['additions']);excluded=set(m['superseded_documents'])
  assert len(variant)==13 and len(set(variant.values()))==13 and len(new_images)==5
  assert set(variant)<=op.keys() and set(variant.values())|new_images<=ap.keys()
  assert not (set(variant)&ap.keys() or new_images&op.keys() or new_images&set(variant.values()))
  assert len(excluded)==2 and excluded<=op.keys()
  old={j['id']:j for j in json.loads(prev.read('02_tables/delivery-index.json'))}
  new={j['id']:j for j in json.loads(patch.read('02_tables/delivery-index.json'))}
  assert len(old)==287 and len(new)==292 and old.keys()<=new.keys()
  same=0; switched=0;added=0
  for k,j in new.items():
   oldj=old.get(k);n=j['output_path']
   if oldj is None:
    assert n in new_images and hashlib.sha256(patch.read(n)).hexdigest()==j['sha256'],k
    added+=1
   elif oldj['output_path'] in variant:
    assert n==variant[oldj['output_path']] and hashlib.sha256(patch.read(n)).hexdigest()==j['sha256'],k
    switched+=1
   else:
    assert n==oldj['output_path'] and j['sha256']==oldj['sha256'] and n not in ap,k
    same+=1
  assert (same,switched,added)==(274,13,5)
  with zipfile.ZipFile(paths['full_project'],'w',compression=zipfile.ZIP_STORED) as dst:
   for n,info in op.items():
    if n in variant or n in excluded:continue
    if n in ap:transfer(patch,ap[n],dst)
    else:transfer(prev,info,dst)
   for n,info in ap.items():
    if n not in op:transfer(patch,info,dst)
  xls=[a for n,a in ap.items() if n.startswith('06_delivery/') and n.endswith('.xlsx')]
  assert len(xls)==1
  with patch.open(xls[0]) as a,paths['catalog'].open('wb') as b:shutil.copyfileobj(a,b)
  with zipfile.ZipFile(paths['revised_png'],'w',compression=zipfile.ZIP_STORED) as dst:
   for n in sorted(set(variant.values())|new_images):transfer(patch,ap[n],dst,n.removeprefix('04_assets/'))
 with zipfile.ZipFile(paths['full_project']) as merged:
  with zipfile.ZipFile(paths['all_images'],'w',compression=zipfile.ZIP_STORED) as dst:
   for n in sorted(j['output_path'] for j in new.values()):transfer(merged,merged.getinfo(n),dst,n.removeprefix('04_assets/'))
  with zipfile.ZipFile(paths['review'],'w',compression=zipfile.ZIP_STORED) as dst:
   for a in merged.infolist():
    if a.filename.startswith('06_delivery/'):transfer(merged,a,dst,a.filename.removeprefix('06_delivery/'))
 for r in records:
  p=paths[r['kind']]
  with zipfile.ZipFile(p) as z:
   assert z.testzip() is None
   ns=z.namelist(); assert len(ns)==len(set(ns))
   if r['kind']=='full_project':
    assert {n for n in ns if n.startswith('04_assets/') and n.endswith('.png')}=={j['output_path'] for j in new.values()}
    assert '完整性复核说明.txt' in ns and '02_tables/完整性逐集对照.csv' in ns
   elif r['kind']=='all_images':assert len(ns)==292 and all(n.endswith('.png') for n in ns)
   elif r['kind']=='revised_png':assert len(ns)==18 and all(n.endswith('.png') for n in ns)
   elif r['kind']=='catalog':assert len([n for n in ns if n.startswith('xl/media/')])==292
   elif r['kind']=='review':assert len([n for n in ns if n.startswith('视觉手册逐页预览/') and n.endswith('.jpg')])==186 and len([n for n in ns if n.endswith('.pptx')])==1
  rec=dict(bytes=p.stat().st_size,sha256=sha(p));assert rec['bytes']<2*1024**3
  if verify:assert all(rec[k]==r[k] for k in rec),r['name']
  else:r.update(rec)
  print('PACKAGE VERIFIED',p.name,rec['bytes'],flush=True)
 return records
if __name__=='__main__':
 p=argparse.ArgumentParser()
 for k in ('base','overlay','out','manifest'):p.add_argument('--'+k,required=True,type=Path)
 a=p.parse_args();derive(a.base,a.overlay,a.out,json.loads(a.manifest.read_text()))
