"""Read rendered frame/event counters from H.264, then recompute timing and controls."""
import csv,json,sys,subprocess as sp,shutil
from pathlib import Path
if not __debug__: raise SystemExit('Use Python without -O')
probe=sys.argv[1] if len(sys.argv)>1 else 'ffprobe'
def pts():
 return [round(float(x['best_effort_timestamp_time'])*1000) for x in json.loads(sp.check_output([probe,'-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json','ski.mp4']))['frames']]
def read(name):
 return [json.loads(x) for x in Path(name+'.jsonl').read_text().splitlines()]
def audit(offset):
 frames=list(csv.DictReader(open('frames.csv',newline='')))
 data=sorted(read('touch')+read('results'),key=lambda e:e['id'])
 times=pts()
 assert len(times)==len(frames)>100 and times[0]==0
 assert [e['id'] for e in data]==list(range(1,len(data)+1))
 assert all(a['ms']<=b['ms'] for a,b in zip(data,data[1:]))
 assert all(a<b for a,b in zip(times,times[1:]))
 assert len(frames)<2048 and len(data)<512
 ff=sp.Popen(['ffmpeg','-v','error','-threads','1','-i','ski.mp4','-filter_threads','1','-vf','crop=220:16:184:802,format=gray','-fps_mode','passthrough','-f','rawvideo','-'],stdout=sp.PIPE)
 seen={};base=float(frames[0]['ms'])
 for i,row in enumerate(frames):
  a=ff.stdout.read(220*16)
  assert len(a)==3520
  code=sum((a[8*220+11*j+4]>127)<<j for j in range(20))
  e=code>>11
  assert (code&2047)==i==int(row['frame']) and e==int(row['e']) and 0<e<=len(data),(i,code)
  assert times[i]==int(row['pts_ms'])==round(float(row['ms'])-base)
  for k in ['run','step','v','x','state']:assert str(data[e-1][k])==row[k]
  for tag in range(len(seen)+1,e+1):seen[tag]=i
 assert ff.stdout.read()==b'' and ff.wait()==0
 assert len(seen)==len(data)
 for d in data:
  i=seen[d['id']]
  assert i==d['frame']+offset,'event index drift'
  assert d['scene']==frames[i]['scene']=='S03' and d['version']==frames[i]['version']=='1.0.0'
  assert times[i]==d['pts_ms'] and float(frames[i]['ms'])>=d['ms']
  assert abs(float(frames[i]['ms'])-d['ms']-d['delay_ms'])<.002
  if i:assert float(frames[i-1]['ms'])<=d['ms']
  if d['kind']=='reset':
   speed=12;pos=210;step=0;held={}
  elif d['kind']=='tick':
   step+=1
   w=0 if step<=5 else 6 if step<11 else -7 if step<16 else 5
   speed=max(3,speed-int(any(q['side']=='R' for q in held.values())))
   left=next((q['x'] for q in held.values() if q['side']=='L'),105)
   pos=int(pos+max(-1,min(1,(left-105)/65))*34+w+.5)
   assert d['wind']==w
   gate={8:145,12:275,16:165,20:245}.get(step)
   assert gate==d['gate']
   expected='FAST' if step==5 and speed>7 else 'MISS' if gate and abs(pos-gate)>38 else 'CLEAR' if step==20 else 'RUN'
   assert d['state']==expected
  elif d['cmd']!='retry':
   for q in d['delta']:
    if d['kind']=='touchstart':held[q['id']]=dict(q,side='L' if q['x']<210 else 'R')
    elif d['kind']=='touchmove':held[q['id']].update(q)
    else:held.pop(q['id'],None)
  assert sorted(held.values(),key=lambda q:q['id'])==d['contacts']
  assert (speed,pos,step)==(d['v'],d['x'],d['step'])
  assert d['brake']==any(q['side']=='R' for q in held.values())
  if d['kind'].startswith('touch'):
   res=data[d['result_id']-1]
   ref=next((q for q in data[d['id']:] if q['kind'] in ['tick','reset'] and (q['run']==d['run'] or d['cmd']=='retry')),d)
   assert res==ref
   assert res['id']>=d['id'] and res['run']==d['result_run']==d['run']+int(d['cmd']=='retry') and res['frame']==d['result_frame']
   assert res['pts_ms']==d['result_pts_ms']
   assert abs(res['ms']-d['ms']-d['result_delay_ms'])<.002
 assert [d['v'] for d in data if d['kind']=='reset']==[12]*4
 assert [d['v'] for d in data if d['kind']=='tick' and d['step']==5]==[8,10,7,7]
 assert any(d['kind']=='touchcancel' and d['run']==2 and not d['contacts'] for d in data)
 assert [d['state'] for d in data if d['kind']=='tick' and d['state']!='RUN']==['FAST','FAST','MISS','CLEAR']
 print('frames',len(times),'events',len(data),'last_pts_ms',times[-1],'max_draw_delay_ms',max(d['delay_ms'] for d in data))
 print('bridge speeds 8 10 7 7 | FAST FAST MISS CLEAR | all video markers match')
if __name__=='__main__':audit(int(sys.argv[2]) if len(sys.argv)>2 else 0)

