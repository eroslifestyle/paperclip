import csv, bisect, collections
ev=collections.defaultdict(list); byrun=collections.defaultdict(list)
for iss,run,ts,st,to,blk in csv.reader(open('ev.tsv'),delimiter='\t'):
    ev[iss].append((ts,st,to))
    if run: byrun[run].append((ts,st,(1 if blk=="1" else 0)))
stab={k:sorted([(ts,st) for ts,st,to in v if to!='in_progress' and st]) for k,v in ev.items()}
out=open('netto.tsv','w')
for rid,iss,ts in csv.reader(open('runstart.tsv'),delimiter='\t'):
    prima='(nessuno)'
    if iss and iss in stab:
        lst=stab[iss]; i=bisect.bisect_left(lst,(ts,''))
        if i>0: prima=lst[i-1][1]
    u=sorted(byrun.get(rid,[]))
    dopo=u[-1][1] if u else ''
    blocchi=int(any(b for _,_,b in u))
    out.write(f"{rid}\t{prima}\t{dopo}\t{blocchi}\n")
