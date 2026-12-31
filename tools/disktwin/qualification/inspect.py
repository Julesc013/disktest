"""Check a trusted DiskTwin test guest without relying on the collector or replaying any command."""
import re, pathlib, sys, hashlib, json, subprocess, io, tarfile, collections
from pathlib import Path
d=Path(sys.argv[1])
console=(d/'console.log').read_text()
sha=re.search(r'([0-9a-f]{64})  /disktwin.py',console)[1]
duration=round(float(re.search(r'^END ([.0-9]+)',console,re.M)[1])-float(re.search(r'^START ([.0-9]+)',console,re.M)[1]),2)
assert 'RESULT 0' in console and 'END_GUEST' in console
z=d/'out'
def stats(name):
 return {line.split()[0]:[int(line.split()[i+1]) for i in (0,2,4,6,11,13)] for line in (z/name).read_text().splitlines()}
before=stats('before')
assert len(before)==20 and before==stats('after')
index=json.loads(next(z.glob('DiskTwin-*.json')).read_bytes())
assert len(index['targets'])==20 and len(list(z.glob('*.tar.zst')))==20
expected={line.split()[0]:line.split()[-1] for line in console.splitlines() if re.match('^/dev/[^ ]+ disk ',line)}
tally=collections.Counter()
family=collections.Counter()
verified=[];gaps=[];cache=set();events=[];nonzero=collections.Counter()
for row in index['targets']:
 device=row['device'];sn=expected[device]
 assert row['code']==0 and row['integrity']=='verified' and row['serial']==sn,(row,sn)
 path=z/Path(row['archive']).name
 with tarfile.open(fileobj=io.BytesIO(subprocess.check_output(['zstd','-qdc',path]))) as tf:
  names=[m for m in tf if m.isfile()]
  data={m.name.partition('/')[2]:tf.extractfile(m).read() for m in names}
  assert len(data)==len(names)
 m=json.loads(data.pop('manifest.json'))
 assert m['files']=={n:hashlib.sha256(b).hexdigest() for n,b in data.items()}
 f=json.loads(data['fixture.json'])
 assert not f['media_included'] and f['media']=='zero-filled' and f['serial']==sn==m['serial'] and f['endpoint']==device
 size=256<<20;sec=512
 if sn.startswith('LAB-SCSI'):
  if sn[-1]=='0':size=4<<40
  if sn[-1]=='1':sec=4096
 if sn.startswith('LAB-NVME'):
  sec=4096
  assert list(f['namespaces'])==[sn.split('-')[-1]]
 if sn.isdigit():size,sec=8<<20,4096
 assert f['geometry'] and (f['geometry']['size_bytes'],f['geometry']['logical_sector_bytes'])==(size,sec),(sn,f['geometry'])
 chain=[]
 for p in m['probes']:
  for k in ('stdout','stderr'):assert len(data[p[k]])==p[k+'_bytes']
  msg=data[p['stdout']]+b'\n'+data[p['stderr']]
  assert not re.search(br'unknown option|unrecognized option|invalid argument to -|invalid output format|^usage: sg_|block device isn.t allowed|unexpected argument',msg,re.I|re.M),(p['label'],msg[:200])
  assert p['status'] in ('ok','nonzero'),p
  if sn.startswith('LAB-USB') and d.name!='first':
   assert not p['label'].startswith(('scsi/vpd','smart/sat','scsi/capacity','ata/'))
  if p.get('shared'):
   key=p['monotonic'],p['label']
   if key in cache:continue
   cache.add(key)
  elif not p.get('offline'):chain.append(p)
  tally[p['status']]+=1
  family[p['label'].partition('/')[0]]+=1
  if p['status']!='ok':nonzero[p['argv'][0],p['returncode']]+=1
 for p in chain+row['packaging']:
  events.extend([(p['monotonic'],1,p['route']),(p['monotonic']+p['seconds'],-1,p['route'])])

 for a,b in zip(chain,chain[1:]):
  gaps.append(b['monotonic']-a['monotonic']-a['seconds'])
 verified.append((sn,f['smart_passed'],len(data)))
assert len(set(sn for sn,_,_ in verified))==20 and min(gaps)>=1
active=collections.Counter();peak=collections.Counter()
for when,change,route in sorted(events):
 for r in ['all',route]:
  active[r]+=change
  peak[r]=max(peak[r],active[r])
  assert 0<=active[r]<={'all':8,'archive':2}.get(r,1)
assert not any(active.values())
summary=dict(sha256=sha,elapsed_cli=duration,index_elapsed=index['seconds'],status=tally,by_family=family,
 unique_shared=len(cache),minimum_gap=min(gaps),peak_devices_and_pack=peak['all'],peak_per_route=max(v for k,v in peak.items() if k not in ('all','archive')),
 peak_archive=peak['archive'],verified=len(verified),health_available=sum(type(p) is bool for _,p,_ in verified),unchanged_counter_sets=len(before),
 payload_files=sum(n for _,_,n in verified), archive_bytes=sum(p.stat().st_size for p in z.glob('*.tar.zst')))
print(json.dumps(summary,indent=2))
print(nonzero)
(d/'audit.json').write_text(json.dumps(summary,indent=2))
