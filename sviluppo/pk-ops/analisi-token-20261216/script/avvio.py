import json,os,re,sys,collections
ROOT='/home/mrxxx/.paperclip/claude-agenti-config/projects'
idx={}
for d,_,fs in os.walk(ROOT):
    for f in fs:
        if f.endswith('.jsonl'): idx[f[:-6]]=os.path.join(d,f)
runs=[l.rstrip('\n').split('\t') for l in open('/tmp/analisi-pc/run7g.txt') if l.strip()]
SEC=['## Fresh session handoff','## Paperclip Wake Payload','## Current request and continuation context','# Continuation Summary']
agg=collections.defaultdict(lambda: collections.Counter()); trovati=0; cache={}
def analizza(path):
    if path in cache: return cache[path]
    first=None; u0=None
    with open(path) as fh:
        for l in fh:
            try:x=json.loads(l)
            except: continue
            if first is None and x.get('type')=='user':
                c=x['message']['content']; first=c if isinstance(c,str) else ''.join(p.get('text','') for p in c if isinstance(p,dict))
            m=x.get('message') if isinstance(x.get('message'),dict) else None
            if x.get('type')=='assistant' and m and 'usage' in m:
                u0=m['usage']; break
    if first is None or u0 is None: cache[path]=None; return None
    pos={s:first.find(s) for s in SEC}
    h=re.search(r'^#{1,3} ',first,re.M); pre=h.start() if h else len(first)
    skills=pre if first.startswith('Paperclip has materialized') else 0
    res={'tot':len(first),'skills':skills,'cw0':u0.get('cache_creation_input_tokens',0),'cr0':u0.get('cache_read_input_tokens',0),
         'cont_dup': first.count('## Objective')>1, 'n_obj': first.count('## Objective')}
    for s in SEC:
        if pos[s]>=0:
            nxt=[p for p in pos.values() if p>pos[s]]; res[s]=(min(nxt) if nxt else len(first))-pos[s]
    cache[path]=res; return res
for rid,sid,ag,reason,i,c,o,fresh,model in runs:
    p=idx.get(sid)
    if not p: agg[ag]['senza_transcript']+=1; continue
    r=analizza(p)
    if not r: agg[ag]['vuoto']+=1; continue
    trovati+=1; a=agg[ag]; a['run']+=1
    for k in ('tot','skills','cw0','cr0'): a[k]+=r[k]
    for s in SEC: a[s]+=r.get(s,0)
    a['dup']+=int(r['cont_dup']); a['input']+=int(i); a['cached']+=int(c); a['out']+=int(o); a['fresh']+=int(fresh=='true')
tot=collections.Counter()
for a in agg.values(): tot.update(a)
agg['TOTALE']=tot
out={k:dict(v) for k,v in agg.items()}
json.dump(out,open('/tmp/analisi-pc/avvio.json','w'),ensure_ascii=False)
print('run con transcript',trovati,'su',len(runs),'| sessioni uniche analizzate',len(cache))
def riga(n,a):
    r=a.get('run',0)
    if not r: return
    print(f"{n[:20]:20} run={r:5} msg1_car={a['tot']/r:8.0f} skill_car={a['skills']/r:7.0f} handoff={a.get(SEC[0],0)/r:6.0f} payload={a.get(SEC[1],0)/r:5.0f} storico={a.get(SEC[2],0)/r:7.0f} riass={a.get(SEC[3],0)/r:6.0f} dup%={100*a['dup']/r:3.0f} cw0={a['cw0']/r:6.0f} cr0={a['cr0']/r:6.0f} in/run={a['input']/r:6.0f} fresh%={100*a['fresh']/r:3.0f}")
riga('TOTALE',tot)
for n,a in sorted(agg.items(), key=lambda kv:-kv[1].get('input',0))[:22]:
    if n!='TOTALE': riga(n,a)
