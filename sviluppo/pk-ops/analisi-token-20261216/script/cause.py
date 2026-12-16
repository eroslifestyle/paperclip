import csv,collections,re,json
R={}
for r in csv.reader(open('/tmp/analisi-pc/runs.tsv'),delimiter='\t',quoting=csv.QUOTE_NONE): R[r[0]]=r
P=json.load(open('/mnt/nvme2/projects/Progetti/token-ledger/prices.json'))
def costo(r):
    m=r[12].lower(); p=P['prices']['default']
    for k in P['_order']:
        if k in m: p=P['prices'].get(k,p); break
    if r[23] not in ('anthropic',''): p=P['prices']['default']
    return (int(r[9])*p['cache_write']+int(r[10])*p['cache_read']+int(r[11])*p['output'])/1e6
V={l.split('\t')[0]:l.rstrip('\n').split('\t') for l in open('/tmp/analisi-pc/vuoti_ids.tsv') if 'solo commento' in l}
CAT=[('1 dichiara "nessuna azione / resta com\'è"', r'nessuna azione|niente da fare|nulla da fare|nessuna novit|niente di nuovo|non cambia|invariat|resta `|resta in |resta com|già (chius|fatt|risolt|gestit|in )|gia\' (chius|fatt)|duplicat'),
     ('2 attesa di cliente, esterno, deploy o monitor', r'attesa|aspett|monitor|non è ancora|ancora in corso|è ancora|in coda|sollecit|ATTESA'),
     ('3 controllo protocollo (presentazione a Eros)', r'presentazion|presentato a eros'),
     ('4 decisione o istruzione di Boss senza cambio stato', r'deciso da boss|decisione|opzione|strada'),
     ('5 riapertura / risveglio ripetuto', r'di nuovo|riapert|ancora una volta|ennesim|wake|risveglio'),
     ('6 lavoro svolto ma stato non aggiornato', r'fatto|completat|corrett|aggiunt|creat|deploy|fix|pubblicat|inviat|caricat|consegnat|generat|aggiornat'),
     ('7 run annullato (testo "cancelled")', r'^cancelled'),]
runcat={}
for rid,ln,body in csv.reader(open('/tmp/analisi-pc/comm_sc.tsv'),delimiter='\t',quoting=csv.QUOTE_NONE):
    b=body.lower(); cat='8 altro'
    for name,rx in CAT:
        if re.search(rx,b): cat=name; break
    if rid not in runcat or cat<runcat[rid]: runcat[rid]=cat
agg=collections.defaultdict(collections.Counter); mot=collections.defaultdict(collections.Counter); age=collections.defaultdict(collections.Counter)
for rid,cat in runcat.items():
    r=R.get(rid); 
    if not r: continue
    agg[cat]['run']+=1; agg[cat]['usd']+=costo(r); agg[cat]['cw']+=int(r[9]); agg[cat]['out']+=int(r[11])
    mot[cat][r[5] or '(nessuno)']+=1; age[cat][V[rid][3]]+=1
tot=sum(a['run'] for a in agg.values()); tu=sum(a['usd'] for a in agg.values())
print('run classificati',tot,'costo',round(tu))
res={}
for cat in sorted(agg):
    a=agg[cat]; print(f"\n{cat}: run={a['run']} ({100*a['run']/tot:.1f}%) ${a['usd']:.0f} ({100*a['usd']/tu:.1f}%) cw/run={a['cw']/a['run']:.0f} out/run={a['out']/a['run']:.0f}")
    print('   motivi:', mot[cat].most_common(6)); print('   agenti:', age[cat].most_common(6))
    res[cat]={'run':a['run'],'usd':round(a['usd'],1),'cw':a['cw'],'out':a['out'],'motivi':mot[cat].most_common(8),'agenti':age[cat].most_common(8)}
json.dump(res,open('/tmp/analisi-pc/cause.json','w'),ensure_ascii=False)
# esempi per categoria
ex=collections.defaultdict(list)
for rid,ln,body in csv.reader(open('/tmp/analisi-pc/comm_sc.tsv'),delimiter='\t',quoting=csv.QUOTE_NONE):
    c=runcat.get(rid)
    if c and len(ex[c])<2: ex[c].append(body[:160])
json.dump(ex,open('/tmp/analisi-pc/cause_esempi.json','w'),ensure_ascii=False)
