import json,os,re,collections,random
ROOT='/home/mrxxx/.paperclip/claude-agenti-config/projects'
files=[]
for d,_,fs in os.walk(ROOT):
    for f in fs:
        if f.endswith('.jsonl'):
            p=os.path.join(d,f); files.append((os.path.getmtime(p),p))
files.sort(reverse=True); files=[p for _,p in files[:600]]
agg=collections.Counter(); n=0; sp=collections.Counter()
for p in files:
    parts=collections.Counter(); ok=False; sysp=0
    for l in open(p):
        try:x=json.loads(l)
        except: continue
        t=x.get('type')
        if t=='api-request-blob':
            c=(x.get('message') or {}).get('content')
            txt=c if isinstance(c,str) else ''.join((q.get('text') or '') if isinstance(q,dict) else str(q) for q in (c or []))
            m=re.search(r'<system-reminder>\s*(.{0,40})',txt)
            if txt.startswith('Paperclip has materialized') or '## Fresh session handoff' in txt[:40000]: k='messaggio di avvio (handoff, storico, skill materializzate)'
            elif m and 'Codebase and user instructions' in m.group(1): k='istruzioni (CLAUDE.md + AGENTS.md agente)'
            elif m and 'Auto-memory' in m.group(1): k='memoria automatica (MEMORY.md)'
            elif m and 'As you answer' in m.group(1): k='contesto utente (email)'
            elif m and 'Attribution' in m.group(1): k='firma git'
            elif txt.lstrip().startswith('# Environment') or '# Environment' in txt[:200]: k='ambiente (cwd, piattaforma)'
            else: k='altro blob'
            parts[k]+=len(txt); ok=True
        elif t=='attachment':
            a=x.get('attachment',{})
            if a.get('type')=='skill_listing': parts['elenco skill (catalogo)']+=len(a.get('content',''))
            elif a.get('type')=='prompt_snapshot':
                sysp=sum(len(s) for s in a.get('systemPrompt',[]) if isinstance(s,str))
                tools=a.get('tools') or a.get('toolDefinitions') or []
                parts['definizioni tool (snapshot)']+=len(json.dumps(tools)) if tools else 0
        elif t=='assistant': break
    if ok:
        n+=1; agg.update(parts); sp['prompt di sistema (snapshot)']+=sysp
print('sessioni campionate',n)
tot=sum(agg.values())+sp['prompt di sistema (snapshot)']
for k,v in (agg+sp).most_common(): print(f"{v/n:9.0f} car. medi  {100*v/tot:5.1f}%  {k}")
print(f"{tot/n:9.0f} car. medi totali")
