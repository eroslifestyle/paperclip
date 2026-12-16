#!/usr/bin/env python3
"""Genera il report HTML dell'analisi Paperclip dai file di aggregazione verificati (stats.json, cause.json, avvio.json)."""
import json, re, csv, collections, datetime, html

D = '/tmp/analisi-pc/'
OUT = '/mnt/nvme2/projects/Progetti/PaperClip/sviluppo/pk-ops/analisi-token-20261216/analisi-completa.html'
S = json.load(open(D + 'stats.json'))
CAUSE = json.load(open(D + 'cause.json'))
AVV = json.load(open(D + 'avvio.json'))
T = S['totale']
DIM = S['dimensioni']
E = html.escape


def it(x, d=0):
    s = f"{x:,.{d}f}"
    return s.replace(',', 'X').replace('.', ',').replace('X', '.')


def usd(milli):
    return '$' + it(milli / 1000)


def M(x, d=1):
    return it(x / 1e6, d) + ' M'


def pct(a, b, d=1):
    return it(100 * a / b, d) + '%' if b else '—'


TOT_USD = T['costo_usd_milli']


def rank(items, fmt, maxv=None, tip=None):
    maxv = maxv or max((v for _, v in items), default=1) or 1
    rows = []
    for name, v in items:
        t = tip(name, v) if tip else f"{name}: {fmt(v)}"
        rows.append(f'<div class="row" role="listitem" tabindex="0" data-tip="{E(t)}"><div class="n">{E(name)}</div>'
                    f'<div class="t"><b style="width:{max(v / maxv * 100, 0.5):.1f}%"></b><span>{fmt(v)}</span></div></div>')
    return '<div class="rank" role="list">' + ''.join(rows) + '</div>'


def tabella(header, rows, num_from=1, cls='', txt=()):
    isnum = lambda i: i >= num_from and i not in txt
    th = ''.join(f'<th class="{"num" if isnum(i) else ""}">{E(h)}</th>' for i, h in enumerate(header))
    trs = []
    for r in rows:
        tds = []
        for i, c in enumerate(r):
            if i == 0:
                tds.append(f'<td class="k">{c}</td>')
            else:
                tds.append(f'<td class="{"num" if isnum(i) else ""}" style="{"" if isnum(i) else "min-width:220px"}">{c}</td>')
        trs.append('<tr>' + ''.join(tds) + '</tr>')
    return f'<div class="tw {cls}"><table><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'


def riga_dim(nome, m):
    return [E(nome), it(m['run']), pct(m['run'], T['run']), M(m['cache_scritta']), M(m['cache_letta'], 0), M(m['output']),
            usd(m['costo_usd_milli']), pct(m['costo_usd_milli'], TOT_USD)]


HDR_DIM = ['Voce', 'Run', '% run', 'Cache scritta', 'Cache letta', 'Output', 'Costo listino', '% costo']


def tab_dim(dim, n=None, filtro=None):
    items = sorted(DIM[dim].items(), key=lambda kv: -kv[1]['costo_usd_milli'])
    if filtro:
        items = [kv for kv in items if filtro(kv[0])]
    if n:
        items = items[:n]
    return tabella(HDR_DIM, [riga_dim(k, v) for k, v in items])


# ---------------- esiti per incrocio dimensione x esito
CROSS = collections.defaultdict(lambda: collections.defaultdict(dict))
for c in S['incrocio']:
    CROSS[c['dim']][c['val']][c['classe']] = c
VUOTO = 'a vuoto: solo commento, stato invariato'
NULLA = 'a vuoto: nessuna azione'
NONMIS = 'non misurabile (prima del 04/11, nessuna traccia azioni)'


def vuoti_di(dim, val):
    d = CROSS[dim][val]
    v = sum(d.get(k, {}).get('run', 0) for k in (VUOTO, NULLA))
    c = sum(d.get(k, {}).get('costo_usd_milli', 0) for k in (VUOTO, NULLA))
    mis = sum(x.get('run', 0) for k, x in d.items() if k != NONMIS)
    return v, c, mis


# ---------------- motivi normalizzati
mot = collections.defaultdict(collections.Counter)
for k, m in DIM['motivo'].items():
    key = k if re.fullmatch(r'[a-z_()]+', k or '') else 'testo di routine (posta, timer…)'
    mot[key].update(m)
mot_vuoti = collections.Counter()
mot_vuoti_c = collections.Counter()
mot_mis = collections.Counter()
for k in DIM['motivo']:
    key = k if re.fullmatch(r'[a-z_()]+', k or '') else 'testo di routine (posta, timer…)'
    v, c, mis = vuoti_di('motivo', k)
    mot_vuoti[key] += v
    mot_vuoti_c[key] += c
    mot_mis[key] += mis

# ---------------- serie giornaliera e settimanale
giorni = sorted(DIM['giorno'].items())
vu_g = collections.Counter()
mis_g = collections.Counter()
for k in DIM['giorno']:
    v, c, mis = vuoti_di('giorno', k)
    vu_g[k] = v
    mis_g[k] = mis
sett = collections.defaultdict(collections.Counter)
for k, m in giorni:
    d = datetime.date.fromisoformat(k)
    w = (d - datetime.timedelta(days=d.weekday())).isoformat()
    sett[w].update(m)
    sett[w]['vuoti'] += vu_g[k]
    sett[w]['misurabili'] += mis_g[k]

# ---------------- esiti
esiti = DIM['esito']
mis_tot = sum(v['run'] for k, v in esiti.items() if k != NONMIS)
mis_usd = sum(v['costo_usd_milli'] for k, v in esiti.items() if k != NONMIS)
v_run = esiti[VUOTO]['run'] + esiti.get(NULLA, {}).get('run', 0)
v_usd = esiti[VUOTO]['costo_usd_milli'] + esiti.get(NULLA, {}).get('costo_usd_milli', 0)

# ---------------- avvio a freddo
A0 = AVV['TOTALE']
n0 = A0['run']
avv_parti = [('Storico del ticket (messaggi in JSON)', A0['## Current request and continuation context'] / n0),
             ('Elenco skill materializzate', A0['skills'] / n0),
             ('Riassunto di continuazione', A0['# Continuation Summary'] / n0),
             ('Fresh session handoff', A0['## Fresh session handoff'] / n0),
             ('Wake payload', A0['## Paperclip Wake Payload'] / n0)]

sk = open('/home/mrxxx/.claude/docs/templates/report-audit-skeleton.html', encoding='utf-8').read()
head = sk.split('<body>')[0].replace('</style>', '.axisx span{min-width:0;white-space:nowrap}.cols .c{min-width:0}\n</style>').replace('TITOLO DEL REPORT', 'Paperclip: analisi completa di token, run a vuoto, sessioni e contesto (16/10 → 16/12/2026)')

# grafico colonne giornaliero (costo)
maxc = max(m['costo_usd_milli'] for _, m in giorni)
cols = ''.join(f'<div class="c" tabindex="0" data-tip="{k[8:10]}/{k[5:7]}: {usd(m["costo_usd_milli"])}, {it(m["run"])} run"><b style="height:{m["costo_usd_milli"] / maxc * 100:.1f}%"></b></div>' for k, m in giorni)
ax_lbl = ''.join(f'<span>{k[8:10]}/{k[5:7]}</span>' if i % 7 == 0 else '<span></span>' for i, (k, _) in enumerate(giorni))
tab_g = tabella(['Giorno', 'Run', 'Run a vuoto', 'Cache scritta', 'Cache letta', 'Output', 'Costo listino', 'Sessioni nuove'],
                [[f'{k[8:10]}/{k[5:7]}', it(m['run']), (it(vu_g[k]) if k >= '2026-11-04' else 'n.m.'), M(m['cache_scritta']), M(m['cache_letta'], 0),
                  M(m['output'], 2), usd(m['costo_usd_milli']), pct(m['fresche'], m['run'], 0)] for k, m in giorni])

# settimanale run a vuoto
wk = sorted(sett.items())
tab_w = tabella(['Settimana dal', 'Run', 'Run misurabili', 'Run a vuoto', '% a vuoto', 'Costo listino'],
                [[f'{k[8:10]}/{k[5:7]}', it(m['run']), it(m['misurabili']), it(m['vuoti']) if m['misurabili'] else 'n.m.',
                  pct(m['vuoti'], m['misurabili']) if m['misurabili'] else 'n.m.', usd(m['costo_usd_milli'])] for k, m in wk])
wk_m = [(k, m) for k, m in wk if m['misurabili']]
maxw = max(100 * m['vuoti'] / m['misurabili'] for _, m in wk_m)
cols_w = ''.join(f'<div class="c" tabindex="0" data-tip="settimana dal {k[8:10]}/{k[5:7]}: {pct(m["vuoti"], m["misurabili"])} a vuoto"><b style="height:{100 * m["vuoti"] / m["misurabili"] / 50 * 100:.1f}%"></b><u style="bottom:calc({100 * m["vuoti"] / m["misurabili"] / 50 * 100:.1f}% + 4px)">{it(100 * m["vuoti"] / m["misurabili"], 0)}%</u></div>' for k, m in wk_m)
ax_w = ''.join(f'<span>{k[8:10]}/{k[5:7]}</span>' for k, _ in wk_m)

# esiti segmentati
ORD_E = [('avanzamento (stato o bloccanti cambiati)', 'var(--s3)'), ('produzione (ticket, file, documenti)', 'var(--o3)'),
         (VUOTO, 'var(--s2)'), (NULLA, 'var(--crit)'), ('senza ticket', 'var(--warn)'), ('fallito', 'var(--o1)'),
         ('annullato senza token', 'var(--rest)')]
seg_e = ''.join(f'<i style="width:{100 * esiti.get(k, {"run": 0})["run"] / mis_tot:.2f}%;background:{c}" tabindex="0" data-tip="{E(k)}: {it(esiti.get(k, {"run": 0})["run"])} run"></i>' for k, c in ORD_E)
leg_e = ''.join(f'<span><i style="background:{c}"></i>{E(k)} · <b>{it(esiti.get(k, {"run": 0})["run"])}</b></span>' for k, c in ORD_E)
tab_e = tabella(['Esito netto del run', 'Run', '% sui misurabili', 'Cache scritta', 'Output', 'Costo listino', '% costo misurabile'],
                [[E(k), it(v['run']), pct(v['run'], mis_tot) if k != NONMIS else '—', M(v['cache_scritta']), M(v['output']), usd(v['costo_usd_milli']),
                  pct(v['costo_usd_milli'], mis_usd) if k != NONMIS else '—'] for k, v in sorted(esiti.items(), key=lambda kv: -kv[1]['run'])])

# cause
cause_items = sorted(CAUSE.items())
rank_cause = rank([(k[2:], v['run']) for k, v in cause_items], lambda v: it(v) + ' run',
                  tip=lambda n, v: f"{n}: {it(v)} run")
tab_cause = tabella(['Causa (dal testo del commento)', 'Run', '% dei run a vuoto', 'Costo listino', 'Output medio', 'Motivi principali', 'Agenti principali'],
                    [[E(k[2:]), it(v['run']), pct(v['run'], esiti[VUOTO]['run']), '$' + it(v['usd']), it(v['out'] / v['run']),
                      E(', '.join(f"{a} {it(b)}" for a, b in v['motivi'][:4])), E(', '.join(f"{a} {it(b)}" for a, b in v['agenti'][:4]))] for k, v in cause_items], num_from=1, txt=(5, 6))

# motivi
mot_rows = sorted(mot.items(), key=lambda kv: -kv[1]['run'])
tab_mot = tabella(['Motivo del risveglio', 'Run', 'Run a vuoto (dal 04/11)', '% a vuoto', 'Costo listino', 'Costo dei run a vuoto'],
                  [[E(k), it(m['run']), it(mot_vuoti[k]), pct(mot_vuoti[k], mot_mis[k]), usd(m['costo_usd_milli']), usd(mot_vuoti_c[k])] for k, m in mot_rows[:24]])
rank_mot = rank([(k, mot_vuoti[k]) for k, _ in sorted(mot_vuoti.items(), key=lambda kv: -kv[1])[:10]], lambda v: it(v) + ' run')

# agenti
ag_rows = sorted(DIM['agente'].items(), key=lambda kv: -kv[1]['costo_usd_milli'])
tab_ag = tabella(['Agente', 'Run', 'Run a vuoto', '% a vuoto', 'Cache scritta', 'Output', 'Costo listino', '% costo'],
                 [[E(k), it(m['run']), it(vuoti_di('agente', k)[0]), pct(*vuoti_di('agente', k)[::2]), M(m['cache_scritta']), M(m['output']),
                   usd(m['costo_usd_milli']), pct(m['costo_usd_milli'], TOT_USD)] for k, m in ag_rows])
rank_ag = rank([(k, m['costo_usd_milli']) for k, m in ag_rows[:15]], usd)

rank_sett = rank([(k, m['costo_usd_milli']) for k, m in sorted(DIM['settore'].items(), key=lambda kv: -kv[1]['costo_usd_milli'])], usd)
rank_cli = rank([(k, m['costo_usd_milli']) for k, m in sorted(DIM['cliente'].items(), key=lambda kv: -kv[1]['costo_usd_milli'])], usd)
rank_tipo = rank([(k, m['costo_usd_milli']) for k, m in sorted(DIM['tipo'].items(), key=lambda kv: -kv[1]['costo_usd_milli'])], usd)
rank_mod = rank([(k, m['costo_usd_milli']) for k, m in sorted(DIM['modello'].items(), key=lambda kv: -kv[1]['costo_usd_milli']) if m['costo_usd_milli'] > 0], usd)

# composizione del costo per voce di token (listino)
P = S['prezzi']
voci = collections.Counter()
for k, m in DIM['modello'].items():
    p = P.get(k)
    if not p:
        continue
    voci['cache scritta'] += m['cache_scritta'] * p['cache_write'] / 1e6
    voci['cache letta'] += m['cache_letta'] * p['cache_read'] / 1e6
    voci['output'] += m['output'] * p['output'] / 1e6
tv = sum(voci.values())
seg_v = ''.join(f'<i style="width:{100 * voci[k] / tv:.1f}%;background:{c}" tabindex="0" data-tip="{k}: ${it(voci[k])}"></i>' for k, c in (('cache scritta', 'var(--o3)'), ('cache letta', 'var(--o2)'), ('output', 'var(--o1)')))
leg_v = ''.join(f'<span><i style="background:{c}"></i>{k} · <b>${it(voci[k])}</b> ({pct(voci[k], tv)})</span>' for k, c in (('cache scritta', 'var(--o3)'), ('cache letta', 'var(--o2)'), ('output', 'var(--o1)')))

# avvio
tot_msg = A0['tot'] / n0
seg_a = ''.join(f'<i style="width:{100 * v / tot_msg:.1f}%;background:{c}" tabindex="0" data-tip="{k}: {it(v)} caratteri"></i>' for (k, v), c in zip(avv_parti, ('var(--o3)', 'var(--s2)', 'var(--o2)', 'var(--o1)', 'var(--rest)')))
leg_a = ''.join(f'<span><i style="background:{c}"></i>{k} · <b>{it(v)}</b> car.</span>' for (k, v), c in zip(avv_parti, ('var(--o3)', 'var(--s2)', 'var(--o2)', 'var(--o1)', 'var(--rest)')))
ag_avv = [(k, v) for k, v in AVV.items() if k != 'TOTALE' and v.get('run', 0) >= 20]
tab_avv = tabella(['Agente', 'Run con transcript', 'Messaggio di avvio (car.)', 'di cui skill', 'di cui storico', 'Riassunto doppio', 'Cache scritta 1ª chiamata', 'Input per run', 'Sessioni nuove'],
                  [[E(k), it(v['run']), it(v['tot'] / v['run']), it(v['skills'] / v['run']), it(v.get('## Current request and continuation context', 0) / v['run']),
                    pct(v['dup'], v['run'], 0), it(v['cw0'] / v['run']), it(v['input'] / v['run']), pct(v['fresh'], v['run'], 0)]
                   for k, v in sorted(ag_avv, key=lambda kv: -kv[1]['input'])])

clienti_note = ('Fonte del cliente: etichetta cliente:* e progetto = MISURATO; titolo del ticket, ticket padre e agente dedicato = STIMA; '
                'progetto «PragmaKreative – Interno»/«Onboarding» senza altri indizi = interno; resto = non attribuito.')
fonte_cli = tabella(['Fonte del cliente', 'Run', '% run', 'Costo listino', '% costo'],
                    [[E(k), it(m['run']), pct(m['run'], T['run']), usd(m['costo_usd_milli']), pct(m['costo_usd_milli'], TOT_USD)]
                     for k, m in sorted(DIM['fonte_cliente'].items(), key=lambda kv: -kv[1]['run'])])
fonte_tipo = tabella(['Fonte del tipo', 'Run', '% run', 'Costo listino', '% costo'],
                     [[E(k), it(m['run']), pct(m['run'], T['run']), usd(m['costo_usd_milli']), pct(m['costo_usd_milli'], TOT_USD)]
                      for k, m in sorted(DIM['fonte_tipo'].items(), key=lambda kv: -kv[1]['run'])])

giorni_n = len(giorni)
media_g = TOT_USD / giorni_n
ult7 = giorni[-8:-1]
media7 = sum(m['costo_usd_milli'] for _, m in ult7) / len(ult7)
fresche = T['fresche']

body = f'''<body><div class="wrap">
<header>
<h1>Paperclip: analisi completa di token, run a vuoto, sessioni e contesto</h1>
<p class="sub">16/12/2026 · per Eros · perimetro: <b>sola lettura</b>, nessuna modifica a Paperclip o al gestionale · dati: {it(T["run"])} run dal 16/10 al 16/12/2026 ({giorni_n} giorni), DB Paperclip + transcript reali delle sessioni.</p>
<div class="tags"><span class="tag"><b>MISURATO</b> letto da DB o transcript</span><span class="tag"><b>STIMA</b> attribuzione o calcolo su dati misurati</span><span class="tag"><b>IPOTESI</b> regola di classificazione, non provata</span></div>
<nav class="toc" aria-label="Indice"><a href="#mappa">Mappa</a><a href="#numeri">Numeri</a><a href="#vuoti">Run a vuoto</a><a href="#cause">Perché</a><a href="#avvio">Avvio e contesto</a><a href="#giorni">Per giorno</a><a href="#chi">Agenti e settori</a><a href="#clienti">Clienti e tipi</a><a href="#piano">Piano</a><a href="#decidi">Decisioni</a><a href="#metodo">Metodo</a></nav>
</header>

<section class="card verdict" aria-labelledby="v">
<div><p class="q" id="v">Dove vanno i token di Paperclip, chi genera i run a vuoto e perché?</p>
<p class="big">{pct(v_run, mis_tot, 0)} a vuoto.</p>
<p>Dal 04/11, quando inizia la traccia delle azioni, {it(v_run)} run su {it(mis_tot)} si sono svegliati, hanno letto tutto il contesto e hanno chiuso senza cambiare nulla: costo a listino {usd(v_usd)}. Non sono run orfani: li genera Paperclip stesso, con risvegli automatici (monitor, riparazione della disposizione, promozioni dalla coda, commenti di altri agenti) su ticket che stanno aspettando.</p>
<ul><li>Il costo vero di ogni run è l'avvio: parte con sessione nuova il {pct(fresche, T["run"], 0)} dei run sull'intero periodo e il 97% negli ultimi 7 giorni; ogni avvio ricarica circa 115.000 caratteri di prompt e istruzioni.</li>
<li>La quota di run a vuoto cresce: dal 18% (settimana del 09/11) al 40% (settimana del 14/12).</li></ul></div>
<div class="grid">
<div class="stat"><div class="v">{usd(TOT_USD)}</div><div class="l">costo a listino dal 16/10 ({it(T["run"])} run)</div><div class="e">MISURATO · token × listino token-ledger</div></div>
<div class="stat"><div class="v">{usd(v_usd)}</div><div class="l">costo dei run a vuoto dal 04/11 ({pct(v_usd, mis_usd, 0)} del periodo)</div><div class="e">MISURATO · esito netto per run</div></div>
<div class="stat"><div class="v">{pct(DIM["modello"]["opus"]["costo_usd_milli"], TOT_USD, 0)}</div><div class="l">del costo su Opus, con il {pct(DIM["modello"]["opus"]["run"], T["run"], 0)} dei run</div><div class="e">MISURATO · usage_json.model</div></div>
</div></section>

<section id="mappa"><h2>Mappa mentale</h2><p class="sub">Tutto il report in una schermata.</p>
<div class="mm"><div class="mm-side mm-l">
<div class="br s1"><h3>Run a vuoto</h3><ul><li>{it(v_run)} run, {usd(v_usd)} dal 04/11</li><li>Il 71% scrive «nessuna azione» o «in attesa»</li></ul></div>
<div class="br s1"><h3>Chi li genera</h3><ul><li>Risvegli automatici di Paperclip, non persone</li><li>Monitor, disposition_repair, commenti, promozioni</li></ul></div>
<div class="br s1"><h3>Costo fisso dell'avvio</h3><ul><li>Sessioni nuove: {pct(fresche, T["run"], 0)} nel periodo, 97% negli ultimi 7 giorni</li><li>~115.000 car. ricaricati a ogni run</li></ul></div>
<div class="br s1"><h3>Dove va la spesa</h3><ul><li>Opus {pct(DIM["modello"]["opus"]["costo_usd_milli"], TOT_USD, 0)} del costo</li><li>Visual {pct(DIM["settore"]["Visual (immagini e video)"]["costo_usd_milli"], TOT_USD, 0)}, Direzione {pct(DIM["settore"]["Direzione e coordinamento"]["costo_usd_milli"], TOT_USD, 0)}</li></ul></div>
</div>
<div class="mm-core"><div class="core"><small>Paperclip, 16/10 → 16/12</small><b>Risvegli inutili + avvio pesante</b><span>Togliere i risvegli e alleggerire l'avvio</span></div></div>
<div class="mm-side mm-r">
<div class="br s2"><h3>Non bastano</h3><ul><li>Filtro risvegli del 16/12: taglia volume, non la quota</li><li>Cambiare modello: non tocca i risvegli</li></ul></div>
<div class="br s3"><h3>Piano (da approvare)</h3><ul><li>Monitor e attese senza LLM</li><li>Stato sempre aggiornato a fine run</li><li>Avvio: riassunto unico, skill e storico ridotti</li></ul></div>
</div></div></section>

<section id="numeri"><h2>Il quadro in numeri</h2><div class="grid g4">
<div class="card stat"><div class="v">{it(T["run"])}</div><div class="l">run con avvio registrato</div><div class="e">MISURATO · altri 2.195 mai partiti</div></div>
<div class="card stat"><div class="v">{M(T["cache_scritta"], 0)}</div><div class="l">token di cache scritta (input fresco)</div><div class="e">MISURATO · usage_json.inputTokens</div></div>
<div class="card stat"><div class="v">{it(T["cache_letta"] / 1e9, 1)} miliardi</div><div class="l">token letti da cache</div><div class="e">MISURATO · cachedInputTokens</div></div>
<div class="card stat"><div class="v">{M(T["output"], 0)}</div><div class="l">token di output</div><div class="e">MISURATO · outputTokens</div></div>
<div class="card stat"><div class="v">{usd(media_g)}</div><div class="l">costo medio al giorno, intero periodo</div><div class="e">MISURATO · listino</div></div>
<div class="card stat"><div class="v">{usd(media7)}</div><div class="l">costo medio al giorno, 09-15/12</div><div class="e">MISURATO · listino</div></div>
<div class="card stat"><div class="v">{pct(fresche, T["run"], 0)}</div><div class="l">run con sessione nuova, intero periodo (97% negli ultimi 7 giorni)</div><div class="e">MISURATO · freshSession</div><div class="bar"><i style="width:{100 * fresche / T["run"]:.0f}%"></i></div></div>
<div class="card stat"><div class="v">{it(T["cache_scritta"] / T["run"])}</div><div class="l">token di input fresco per run</div><div class="e">MISURATO · media</div></div>
</div>
<div class="grid g2" style="margin-top:16px">
<div class="card"><h3>Da cosa è fatto il costo</h3><p class="cap">Costo a listino diviso per voce di token. La cache letta costa poco per token ma è enorme in volume.</p><div class="seg" role="img" aria-label="Costo per voce di token">{seg_v}</div><div class="legend">{leg_v}</div></div>
<div class="card"><h3>Costo per modello</h3><p class="cap">Dollari a listino, dal 16/10. Gemini e modelli locali a costo 0 (fuori listino).</p>{rank_mod}</div>
</div></section>

<section id="vuoti"><h2>Run a vuoto: quanti sono</h2>
<p class="sub">Esito netto di ogni run: stato del ticket prima della presa in carico confrontato con lo stato a fine run, più le azioni registrate (commenti, ticket creati, allegati, prodotti, documenti). Il riassunto automatico di fine run (continuation-summary, scritto da {it(59785)} run) non conta come produzione.</p>
<div class="card"><h3>Esiti dei {it(mis_tot)} run misurabili (dal 04/11)</h3><div class="seg" role="img" aria-label="Esiti dei run misurabili">{seg_e}</div><div class="legend">{leg_e}</div></div>
<div style="margin-top:16px">{tab_e}</div>
<div class="grid g2" style="margin-top:16px">
<div class="card"><h3>Quota di run a vuoto per settimana</h3><p class="cap">% dei run misurabili. Asse da 0 a 50%.</p>
<div class="cols" role="img" aria-label="Quota settimanale di run a vuoto in crescita"><div class="gl" style="bottom:100%"><i>50%</i></div><div class="gl" style="bottom:50%"><i>25%</i></div><div class="bars">{cols_w}</div></div><div class="axisx">{ax_w}</div>
<details><summary>Vedi come tabella</summary>{tab_w}</details></div>
<div class="card"><h3>Motivi che generano più run a vuoto</h3><p class="cap">Run a vuoto per motivo di risveglio, dal 04/11.</p>{rank_mot}</div>
</div>
<h3 style="margin-top:24px">Tutti i motivi di risveglio</h3>{tab_mot}
<div class="card" style="margin-top:16px"><h3>Run orfani e run falliti (dal 04/11)</h3><ul style="margin:8px 0 0;padding-left:18px;font-size:14px">
<li><b>Senza ticket: 692 run.</b> Segreteria 538 (routine «Posta nuova da leggere e smistare»), ArchivioManager 66, Boss 53. Origine: automazione 587, timer 81. Sono orfani per costruzione: la routine posta non apre un ticket.</li>
<li><b>Falliti: 3.518 run</b>, quasi senza token (costo $20). Codici: acpx_turn_failed 2.044, adapter_failed 567, provider_quota 414, process_lost 363. Boss 1.691, ContentCreatorGemini 532 (agente ora terminato). Giorno peggiore 13/11 con 1.363 falliti.</li></ul></div>
</section>

<section id="cause"><h2>Perché restano vuoti: le cause</h2>
<p class="sub">Ho letto i {it(16644)} commenti scritti dai {it(esiti[VUOTO]["run"])} run «solo commento, stato invariato» e li ho classificati con regole sul testo (IPOTESI: le regole sono in fondo). Ogni run va nella prima causa che corrisponde.</p>
<div class="grid g2"><div class="card"><h3>Run per causa</h3>{rank_cause}</div>
<div class="card"><h3>Cosa significa</h3><ul style="margin:8px 0 0;padding-left:18px;font-size:14px">
<li><b>Nessuna azione / resta com'è (36%)</b>: l'agente stesso dice che non c'era niente da fare. Il risveglio era inutile.</li>
<li><b>Attesa (35%)</b>: il ticket aspetta cliente, deploy o un servizio esterno. Paperclip sveglia l'agente per controllare (monitor_due) e lui conferma che aspetta ancora. Controllo che potrebbe fare uno script.</li>
<li><b>Lavoro svolto ma stato non aggiornato (12%)</b>: lavoro vero, ma lo stato resta uguale. Così Paperclip lo risveglia (disposition_repair).</li>
<li><b>Decisioni di Boss senza cambio stato (5%)</b>: Boss risponde, ma il ticket resta dov'è.</li></ul></div></div>
<h3 style="margin-top:24px">Dettaglio per causa</h3>{tab_cause}
</section>

<section id="avvio"><h2>Sessioni, contesto e memoria: il costo dell'avvio</h2>
<p class="sub">Transcript reali delle sessioni agenti (~/.paperclip/claude-agenti-config/projects). Verifica sui transcript: inputTokens di Paperclip = input + cache scritta, cachedInputTokens = cache letta (coincide al token su 3 run e su tutti i {it(33796)} run con il dettaglio in result_json).</p>
<div class="grid g4">
<div class="card stat"><div class="v">97%</div><div class="l">sessioni nuove negli ultimi 7 giorni</div><div class="e">MISURATO · 5.037 run con transcript</div></div>
<div class="card stat"><div class="v">{it(A0["cw0"] / n0)}</div><div class="l">token scritti in cache alla 1ª chiamata</div><div class="e">MISURATO · {pct(A0["cw0"], A0["input"], 0)} dell'input del run</div></div>
<div class="card stat"><div class="v">{pct(A0["dup"], n0, 0)}</div><div class="l">run con il riassunto di continuazione ripetuto due volte</div><div class="e">MISURATO · 2 sezioni «## Objective»</div></div>
<div class="card stat"><div class="v">~115.000</div><div class="l">caratteri di prompt all'avvio</div><div class="e">MISURATO · 600 sessioni recenti</div></div>
</div>
<div class="grid g2" style="margin-top:16px">
<div class="card"><h3>Prompt d'avvio, parti fisse</h3><p class="cap">Media su 600 sessioni recenti, caratteri.</p>
{rank([("Prompt di sistema", 40879), ("Istruzioni: ~/.paperclip/CLAUDE.md + memoria agente", 39792), ("Messaggio di avvio del run", 19372), ("Ambiente (cwd, piattaforma)", 13976), ("Catalogo skill", 1290)], lambda v: it(v) + " car.")}
<p class="note">Dentro le istruzioni: ~/.paperclip/CLAUDE.md 20.176 car. (100% sessioni) e MEMORY.md dell'agente 4.743 car. (99%).</p></div>
<div class="card"><h3>Messaggio di avvio del run, per parte</h3><p class="cap">Media su 5.037 run (7 giorni): {it(tot_msg)} caratteri.</p><div class="seg" role="img" aria-label="Composizione del messaggio di avvio">{seg_a}</div><div class="legend">{leg_a}</div></div>
</div>
<h3 style="margin-top:24px">Avvio per agente (agenti con almeno 20 run in 7 giorni)</h3>{tab_avv}
<div class="card" style="margin-top:16px"><h3>Come scorre una sessione oggi</h3><div class="steps">
<div class="step"><h3>Risveglio</h3><p>Evento automatico o assegnazione. 58% dei run da automazione, 41% da assegnazione.</p></div>
<div class="step"><h3>Sessione nuova</h3><p>Nel 97% dei casi non riprende la sessione precedente: la rotazione scatta a 150.000 token di input cumulato.</p></div>
<div class="step"><h3>Ricarica tutto</h3><p>Prompt, CLAUDE.md, memoria, skill, storico del ticket in JSON, riassunto (42%: due volte).</p></div>
<div class="step"><h3>Lavora o conferma</h3><p>Nel {pct(v_run, mis_tot, 0)} dei run misurabili non cambia nulla e scrive un commento.</p></div>
<div class="step"><h3>Riassunto</h3><p>Scrive il continuation-summary, che il run dopo rilegge.</p></div></div></div>
</section>

<section id="giorni"><h2>Consumo giorno per giorno</h2>
<div class="card"><h3>Costo a listino al giorno</h3><p class="cap">Dal 16/10 al 16/12 (oggi parziale). Asse da zero.</p>
<div class="cols" role="img" aria-label="Costo giornaliero a listino"><div class="gl" style="bottom:100%"><i>{it(maxc / 1000)}</i></div><div class="gl" style="bottom:50%"><i>{it(maxc / 2000)}</i></div><div class="bars" style="gap:1px">{cols}</div></div><div class="axisx" style="gap:1px">{ax_lbl}</div>
<details><summary>Vedi come tabella (tutti i giorni)</summary>{tab_g}</details></div>
</section>

<section id="chi"><h2>Agenti, reparti e settori</h2>
<div class="grid g2"><div class="card"><h3>Settori: costo a listino</h3><p class="cap">Settore = reparto dalla gerarchia (reports_to), raggruppato (IPOTESI sul raggruppamento).</p>{rank_sett}</div>
<div class="card"><h3>I 15 agenti più costosi</h3>{rank_ag}</div></div>
<h3 style="margin-top:24px">Settori</h3>{tab_dim("settore")}
<h3 style="margin-top:24px">Reparti (dalla gerarchia)</h3>{tab_dim("reparto")}
<h3 style="margin-top:24px">Tutti gli agenti</h3>{tab_ag}
</section>

<section id="clienti"><h2>Clienti e tipi di contenuto</h2>
<div class="grid g2"><div class="card"><h3>Clienti: costo a listino</h3><p class="cap">{E(clienti_note)}</p>{rank_cli}</div>
<div class="card"><h3>Tipo di contenuto: costo a listino</h3><p class="cap">Tipo dai file allegati al ticket (o al padre) quando ci sono; altrimenti dal reparto dell'agente (IPOTESI).</p>{rank_tipo}</div></div>
<h3 style="margin-top:24px">Clienti</h3>{tab_dim("cliente")}
<h3 style="margin-top:24px">Quanto è certa l'attribuzione del cliente</h3>{fonte_cli}
<h3 style="margin-top:24px">Tipi di contenuto</h3>{tab_dim("tipo")}
<h3 style="margin-top:24px">Quanto è certo il tipo</h3>{fonte_tipo}
<h3 style="margin-top:24px">Modelli</h3>{tab_dim("modello")}
<h3 style="margin-top:24px">Origine del run</h3>{tab_dim("origine")}
</section>

<section id="piano"><h2>Piano per azzerare i run a vuoto (da approvare)</h2>
<div class="tw"><table><thead><tr><th>#</th><th>Intervento</th><th>Colpisce</th><th>Recupero stimato</th><th>Rischio</th></tr></thead><tbody>
<tr><td class="k">1</td><td>Monitor e attese controllati da script, senza modello: l'agente si sveglia solo se il servizio o il cliente ha risposto</td><td>Causa «attesa» (5.034 run) e motivo monitor_due</td><td>STIMA fino a {usd(CAUSE["2 attesa di cliente, esterno, deploy o monitor"]["usd"] * 1000)} sul periodo</td><td><span class="chip mid">Medio: serve un controllo affidabile per ogni tipo di attesa</span></td></tr>
<tr><td class="k">2</td><td>Stato sempre aggiornato a fine run (regola nelle istruzioni + controllo automatico): niente disposition_repair a catena</td><td>«Lavoro svolto ma stato non aggiornato» (1.745) e motivo disposition_repair</td><td>STIMA fino a {usd(CAUSE["6 lavoro svolto ma stato non aggiornato"]["usd"] * 1000)}</td><td><span class="chip ok">Basso</span></td></tr>
<tr><td class="k">3</td><td>Filtro risvegli esteso: niente risveglio se l'ultimo run sullo stesso ticket ha scritto «nessuna azione» e da allora non è arrivato nulla di nuovo da una persona</td><td>«Nessuna azione / resta com'è» (5.302 run)</td><td>STIMA fino a {usd(CAUSE[list(CAUSE)[0]]["usd"] * 1000)}</td><td><span class="chip mid">Medio: va verificato che nessuna richiesta vera venga saltata</span></td></tr>
<tr><td class="k">4</td><td>Avvio leggero: riassunto di continuazione una volta sola, elenco skill solo su richiesta, storico del ticket limitato agli ultimi messaggi utili</td><td>Ogni run: ~32.650 token scritti in cache alla 1ª chiamata</td><td>IPOTESI: −30/−40% dell'input fresco, da misurare con una prova</td><td><span class="chip mid">Medio: meno contesto = rischio di perdere dettagli</span></td></tr>
<tr><td class="k">5</td><td>Accorciare ~/.paperclip/CLAUDE.md (20.176 car. in ogni sessione)</td><td>Tutti i run</td><td>IPOTESI: ~5.000 token in meno per run</td><td><span class="chip ok">Basso</span></td></tr>
<tr><td class="k">6</td><td>Boss: risposte che cambiano stato o assegnano; niente risveglio su commenti informativi di altri agenti</td><td>Boss: primo agente per run a vuoto</td><td>Compreso nei punti 1-3</td><td><span class="chip ok">Basso</span></td></tr>
</tbody></table></div>
<p class="note">I recuperi delle righe 1-3 sono un tetto massimo (costo a listino di quei run sul periodo), non un risparmio garantito. I punti si misurano dopo con lo stesso script.</p>
</section>

<section id="decidi"><h2>Cosa mi serve da te</h2>
<div class="card dec"><p><b>Stato:</b> nessuna modifica fatta. Analisi in sola lettura.</p><ol>
<li><b>Punti 1, 2 e 3 (run a vuoto).</b> Li faccio preparare a WebDeveloper/AutomationEngineer con prova prima/dopo?</li>
<li><b>Punto 4 (avvio leggero).</b> Prima una prova su 2-3 agenti per 24 ore?</li>
<li><b>Punto 5 (~/.paperclip/CLAUDE.md).</b> Lo riduco io e te lo mostro prima di applicarlo?</li></ol></div>
<div class="card" style="margin-top:16px"><h3>Cosa NON è verificato</h3><ul style="margin:8px 0 0;padding-left:18px;font-size:14px">
<li><b>Prima del 04/11</b> activity_log non esiste: l'esito di {it(esiti[NONMIS]["run"])} run (ottobre e inizio novembre) non è misurabile; token e costo sì.</li>
<li><b>Listino:</b> prezzi del token-ledger (prices.json), non verificati sul listino ufficiale attuale; Opus 15/75 $/M, Sonnet 3/15, Haiku 1/5, cache scritta ×1,25, letta ×0,1. Costo reale = abbonamento, non questo.</li>
<li><b>Ottobre:</b> nessun dettaglio cache scritta in result_json; applico la stessa regola (inputTokens = cache scritta), STIMA.</li>
<li><b>Gemini, chatweb, locali:</b> costo 0 perché fuori listino del ledger.</li>
<li><b>Cliente</b>: {pct(DIM["fonte_cliente"].get("titolo (STIMA)", {"run": 0})["run"] + DIM["fonte_cliente"].get("ticket padre (STIMA)", {"run": 0})["run"] + DIM["fonte_cliente"].get("agente dedicato (STIMA)", {"run": 0})["run"], T["run"], 0)} dei run attribuiti per STIMA; NIPEC, PHD System, Demetra e Bodycharme tenuti separati come nell'anagrafica del gestionale (il ponte consumi invece unisce NIPEC e PHD System).</li>
<li><b>Tipo di contenuto:</b> {pct(DIM["fonte_tipo"]["reparto agente (IPOTESI)"]["run"], T["run"], 0)} dei run dal reparto dell'agente, non dai file prodotti (solo 667 ticket hanno allegati con tipo).</li>
<li><b>Cause dei run a vuoto:</b> classificate con regole sul testo del commento; non lette a mano una per una.</li>
<li><b>Transcript:</b> trovati per 5.037 run su 10.604 negli ultimi 7 giorni; la scomposizione dell'avvio vale su questi.</li>
<li><b>Prompt di sistema e definizioni dei tool</b>: misurati in caratteri, non in token.</li></ul></div>
</section>

<footer id="metodo"><p><b>Fonti e ripetibilità.</b> DB Paperclip (Postgres :54329, sola lettura): heartbeat_runs (usage_json, result_json), agent_wakeup_requests, activity_log (azioni con actor_type=agent per run), document_revisions + issue_documents (escluso continuation-summary), issue_comments (created_by_run_id), issues, issue_labels, projects, agents (reports_to), issue_attachments + assets. Transcript: ~/.paperclip/claude-agenti-config/projects/*/*.jsonl. Listino: /mnt/nvme2/projects/Progetti/token-ledger/prices.json. Script: cartella <code>script/</code> accanto a questo file (export.sql, netto.py, aggrega.py, cause.py, avvio.py, blob.py, report.py); aggrega.py verifica che ogni scomposizione sommi al totale. Estrazione del 16/12/2026 sera.</p>
<p><b>Regole delle cause (ordine di priorità):</b> 1 «nessuna azione|niente da fare|nessuna novità|resta `…`|già chiuso/fatto»; 2 «attesa|aspett|monitor|non è ancora|in coda»; 3 «presentazion»; 4 «deciso da boss|decisione|opzione»; 5 «di nuovo|riapert|wake»; 6 «fatto|completat|corrett|deploy|fix|pubblicat|inviat…»; 7 «cancelled»; 8 altro.</p></footer>
</div></body></html>'''
open(OUT, 'w', encoding='utf-8').write(head + body)
print(OUT, len(head + body))
