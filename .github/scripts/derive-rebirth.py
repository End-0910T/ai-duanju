from pathlib import Path
import argparse,hashlib,json,shutil,zipfile,copy
LIMIT=45*1024**2
STAMP='20261208'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
 return h.hexdigest()
def transfer(src,item,dst,name):
 i=copy.copy(item);i.filename=i.orig_filename=name
 with src.open(item) as v,dst.open(i,'w') as f:shutil.copyfileobj(v,f,1048576)
def derive(archive,out):
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  cfg=json.loads(z.read('project-config.json'))
  assert cfg['episodes']==80 and cfg['raw_scene_headers']==166
  cnt=cfg['planned_images']
  assert json.loads(z.read('05_review/asset-audit.json'))['accepted']==cnt
  png=[i for i in z.infolist() if i.filename.startswith('04_assets/') and i.filename.endswith('.png')]
  assert len(png)==len({i.filename for i in png})==cnt
  paths={a['output_path']:a['sha256'] for a in json.loads(z.read('02_tables/delivery-index.json'))}
  assert set(paths)=={i.filename for i in png}
  for i in png:
   assert hashlib.sha256(z.read(i)).hexdigest()==paths[i.filename],i.filename
  outs=[dict(kind='full_project',name=archive.name)]
  all_name='rebirth_all_png_'+STAMP+'.zip'
  with zipfile.ZipFile(out/all_name,'w',compression=zipfile.ZIP_STORED) as dst:
   for i in sorted(png,key=lambda i:i.filename):transfer(z,i,dst,i.filename.removeprefix('04_assets/'))
  outs.append(dict(kind='all_png',name=all_name))
  xlsx,=[i for i in z.infolist() if i.filename.startswith('06_delivery/') and i.filename.endswith('.xlsx')]
  cat='rebirth_catalog_'+STAMP+'.xlsx'
  with z.open(xlsx) as item,(out/cat).open('wb') as f:shutil.copyfileobj(item,f,1048576)
  outs.append(dict(kind='catalog',name=cat))
  rev='rebirth_review_'+STAMP+'.zip'
  with zipfile.ZipFile(out/rev,'w',compression=zipfile.ZIP_STORED) as dst:
   for i in z.infolist():
    if i.filename.startswith('06_delivery/') and not i.filename.endswith('.xlsx'):
     transfer(z,i,dst,i.filename.removeprefix('06_delivery/'))
   for n in ('02_tables/逐集资产对照.csv','02_tables/美术差异与连续性备忘.csv'):
    transfer(z,z.getinfo(n),dst,n.removeprefix('02_tables/'))
  outs.append(dict(kind='review',name=rev))
  # Keep scene camera sets and outfit pairs in indivisible packs when using small ZIPs.
  for cat in ('characters','scenes','props','vfx'):
   entries=sorted((i for i in png if i.filename.split('/')[1]==cat),key=lambda i:i.filename)
   if not entries:continue
   groups={}
   for i in entries:
    label=Path(i.filename).name.split('_')
    group='_'.join(label[:3] if cat=='characters' else label[:1])
    groups.setdefault(group,[]).append(i)
   allpacks=[];one=[];count=0;overhead=200
   for subset in groups.values():
    nb=sum(i.file_size+2*len(i.filename.encode())+overhead for i in subset)
    assert nb<LIMIT
    if count+nb>=LIMIT and one:allpacks.append(one);one=[];count=0
    one.extend(subset);count+=nb
   if one:allpacks.append(one)
   for t,sub in enumerate(allpacks,1):
    small=f'rebirth_{cat}_{t:02d}_{STAMP}.zip'
    with zipfile.ZipFile(out/small,'w',compression=zipfile.ZIP_STORED) as dst:
     for i in sub:transfer(z,i,dst,i.filename.removeprefix('04_assets/'))
    assert (out/small).stat().st_size<=LIMIT
    outs.append(dict(kind='split_'+cat,name=small,png=len(sub)))
  assert sum(a.get('png',0) for a in outs)==cnt
 for a in outs:
  p=out/a['name'];a.update(cloud_name=a['name'],bytes=p.stat().st_size,sha256=sha(p))
  assert a['bytes']<2*1024**3
 return outs
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--archive',type=Path,required=True)
 p.add_argument('--out',type=Path,required=True)
 p.add_argument('--expect',type=Path)
 a=p.parse_args()
 v=derive(a.archive,a.out)
 if a.expect:
  data=json.loads(a.expect.read_text())
  assert len(data)==len(v)
  assert all(all(k in actual and actual[k]==wanted[k] for k in ('kind','name','bytes','sha256')) for actual,wanted in zip(v,data))
  print(f'All {len(v)} assets reproduce the independently computed manifest')
 else:print(json.dumps(v,ensure_ascii=False))
