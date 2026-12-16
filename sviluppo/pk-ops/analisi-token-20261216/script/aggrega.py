#!/usr/bin/env python3
"""Aggregazione unica dei run Paperclip (fonte: runs.tsv/issues.tsv/agents.tsv/attach.tsv esportati dal DB).
Ogni scomposizione viene verificata: somma = totale (assert). Output: stats.json."""
import csv, json, re, collections, sys

D = '/tmp/analisi-pc/'
PRICES = json.load(open('/mnt/nvme2/projects/Progetti/token-ledger/prices.json'))
ORDER, PR = PRICES['_order'], PRICES['prices']

def prezzo(model):
    m = (model or '').lower()
    for k in ORDER:
        if k in m:
            return k, PR.get(k, PR['default'])
    return 'default', PR['default']

# ---------------- agenti, reparto, settore, tipo
A = {}
for r in csv.reader(open(D + 'agents.tsv'), delimiter='\t'):
    A[r[0]] = dict(name=r[1], boss=r[2], status=r[3], adapter=r[4])

def reparto(aid, depth=0):
    a = A.get(aid)
    if not a or depth > 10:
        return '?'
    if a['name'] == 'Boss':
        return 'Boss'
    p = A.get(a['boss'])
    if not p or p['name'] == 'Boss':
        return a['name']
    return reparto(a['boss'], depth + 1)

SEGRETERIE = {'Sabrina', 'Greta', 'Ada', 'Luna', 'Mara', 'Marta', 'Paola', 'Lia', 'Lia · Bodycharme', 'Lia · PHD System',
              'Gina', 'Segreteria', 'SegreteriaExec', 'SerGiulius', 'SegreteriaTest'}
DIREZIONE = {'Boss', 'RegistaClienti', 'Merge', 'BusinessPlanner', 'FinanceManager', 'FinanceExec', 'LegalCounsel', 'LegalExec',
             'ComplianceAuditor', 'ComplianceExec'}
TEST = {'ProvaQwen4Strata', 'Test Antigravity', 'Qwen', 'DeepSeek', 'ContentCreatorGemini'}
SETTORE_REPARTO = {
    'ArtDirector': 'Visual (immagini e video)', 'ThreeDArtist': 'Visual (immagini e video)', 'PhotoEditor': 'Visual (immagini e video)',
    'BrandIdentity': 'Visual (immagini e video)', 'Muse': 'Visual (immagini e video)',
    'SocialManager': 'Social', 'SocialPublisher': 'Social', 'AdsManager': 'Social',
    'ContentCreator': 'Contenuti e brand', 'BrandStrategist': 'Contenuti e brand', 'SeoSpecialist': 'Contenuti e brand',
    'AnalistaConcorrenza': 'Contenuti e brand', 'CompetitorAnalyst': 'Contenuti e brand',
    'TraduzioniQC': 'Traduzioni', 'Traduttore': 'Traduzioni', 'TraduttorePY': 'Traduzioni', 'RevisoreES-PY': 'Traduzioni',
    'WebDeveloper': 'Sviluppo', 'ReaManager': 'Sviluppo', 'TelegramAppLead': 'Sviluppo', 'GestionaleDev': 'Sviluppo',
    'MobileDeveloper': 'Sviluppo', 'FrontendDeveloper': 'Sviluppo', 'AiEngineer': 'Sviluppo', 'PaymentSpecialist': 'Sviluppo',
    'UxWebDesigner': 'Sviluppo',
    'InfraEngineer': 'Sistemi e manutenzione', 'AutomationEngineer': 'Sistemi e manutenzione', 'Medico': 'Sistemi e manutenzione',
    'CloudEngineer': 'Sistemi e manutenzione', 'SecuritySpecialist': 'Sistemi e manutenzione', 'ArchivioManager': 'Sistemi e manutenzione',
    'QualityControl': 'Controllo qualità',
}

def settore(name, rep):
    if name in TEST or rep in TEST:
        return 'Prove e test'
    if name in SEGRETERIE or rep in SEGRETERIE:
        return 'Segreterie e clienti'
    if name in DIREZIONE or rep in DIREZIONE:
        return 'Direzione e coordinamento'
    return SETTORE_REPARTO.get(rep, 'Altro')

VIDEO = {'VideoEditor', 'MotionDesigner', 'AvatarStudio', 'VideoExec', 'YouTubeManager'}
IMG = {'ArtDirector', 'PhotoEditor', 'PhotoExec', 'VisualExec', 'ThreeDArtist', 'ThreeDExec', 'BrandIdentity', 'BrandIdentityExec'}
AUDIO = {'SpotifySpecialist'}
MISTO = {'Muse', 'QualityControl', 'ArchivioManager'}

def tipo_agente(name, sett):
    if name in VIDEO or name.startswith('Yt'):
        return 'video'
    if name in IMG:
        return 'immagine'
    if name in AUDIO:
        return 'audio'
    if name in MISTO:
        return 'misto (immagine, video, testo)'
    if sett in ('Sviluppo', 'Sistemi e manutenzione'):
        return 'coding e sistemi'
    if sett in ('Contenuti e brand', 'Traduzioni', 'Social'):
        return 'testo e copy'
    if sett == 'Prove e test':
        return 'prove'
    return 'coordinamento e comunicazione'

# ---------------- clienti
CLIENTI_RE = [
    ('phdsystem', r'phd ?system'), ('nipec', r'\bnipec\b'), ('keyok', r'key ?ok|key ?center'), ('dreamnailsgaia', r'dream ?nails|\bgaia\b'),
    ('giadabeauty', r'giada'), ('chacochips', r'chaco'), ('demetra', r'demetra'), ('bodycharme', r'body ?charme'),
    ('erosdegrande', r'eros ?de ?grande|social personali'),
]
ETICHETTA = {'phd': 'phdsystem'}  # anagrafica gestionale: NIPEC e PHD System sono clienti distinti (progetto-fable.md §9.2)
PROGETTO = {'KeyOk': 'keyok', 'DreamNailsGaia': 'dreamnailsgaia', 'ErosDeGrande': 'erosdegrande',
            'Social personali Eros': 'erosdegrande'}
INTERNI = {'PragmaKreative – Interno', 'Onboarding'}
AGENTE_CLIENTE = {'Sabrina': 'nipec', 'Lia · PHD System': 'phdsystem', 'Greta': 'dreamnailsgaia', 'Marta': 'keyok', 'Mara': 'chacochips',
                  'Luna': 'giadabeauty', 'Ada': 'demetra', 'Lia · Bodycharme': 'bodycharme', 'Gina': 'erosdegrande',
                  'Paola': 'pragmakreative (interno)'}

I = {}
for r in csv.reader(open(D + 'issues.tsv'), delimiter='\t', quoting=csv.QUOTE_NONE):
    if len(r) < 11:
        continue
    I[r[0]] = dict(ident=r[1], title=r[2], project=r[3], parent=r[4], status=r[5], created=r[6], labels=r[7])

def cliente_diretto(iss):
    for l in iss['labels'].split(','):
        if l.startswith('cliente:'):
            k = l.split(':', 1)[1].strip()
            k = ETICHETTA.get(k, k)
            k = 'pragmakreative (interno)' if k == 'pragmakreative' else k
            return k, 'etichetta'
    if iss['project'] in PROGETTO:
        return PROGETTO[iss['project']], 'progetto'
    t = iss['title'].lower()
    for k, rx in CLIENTI_RE:
        if re.search(rx, t):
            return k, 'titolo (STIMA)'
    return None, None

_cache = {}
def cliente_ticket(iid, depth=0):
    if iid in _cache:
        return _cache[iid]
    iss = I.get(iid)
    if not iss or depth > 12:
        return None, None
    k, src = cliente_diretto(iss)
    if not k and iss['parent']:
        k, src0 = cliente_ticket(iss['parent'], depth + 1)
        src = 'ticket padre (STIMA)' if k else None
    _cache[iid] = (k, src)
    return k, src

ATT = collections.defaultdict(collections.Counter)
for r in csv.reader(open(D + 'attach.tsv'), delimiter='\t'):
    ATT[r[0]][r[1]] += int(r[2])

def tipo_ticket(iid, depth=0):
    iss = I.get(iid)
    if not iss or depth > 12:
        return None
    c = ATT.get(iid)
    if c:
        top = c.most_common(1)[0][0]
        return {'image': 'immagine', 'video': 'video', 'audio': 'audio'}.get(top, 'documento')
    return tipo_ticket(iss['parent'], depth + 1) if iss['parent'] else None

# ---------------- esito netto (stato prima della presa in carico vs fine run)
NETTO = {}
for r in csv.reader(open(D + 'netto.tsv'), delimiter='\t'):
    NETTO[r[0]] = (r[1], r[2], r[3] == '1')
VUOTI_IDS = open(D + 'vuoti_ids.tsv', 'w')
# ---------------- run
COLS = ['id', 'day', 'hour', 'agent', 'issue', 'reason', 'source', 'status', 'errcode', 'inp', 'cached', 'out', 'model', 'fresh',
        'dur', 'n_eff', 'n_comm', 'n_upd', 'n_new', 'n_file', 'n_doc', 'comm_car', 'billing', 'provider']
Z = lambda: collections.defaultdict(lambda: collections.Counter())
dims = {k: Z() for k in ['giorno', 'agente', 'reparto', 'settore', 'cliente', 'fonte_cliente', 'tipo', 'fonte_tipo', 'modello',
                          'motivo', 'origine', 'stato', 'classe', 'provider', 'esito']}
cross = collections.defaultdict(collections.Counter)  # (dimensione, valore, classe) -> metriche
tot = collections.Counter()
vuoti_motivo_agente = collections.Counter()
for r in csv.reader(open(D + 'runs.tsv'), delimiter='\t', quoting=csv.QUOTE_NONE):
    x = dict(zip(COLS, r))
    ag = A.get(x['agent'], {'name': '?'})['name']
    rep = reparto(x['agent'])
    sett = settore(ag, rep)
    inp, cr, out = int(x['inp']), int(x['cached']), int(x['out'])
    pk, p = prezzo(x['model'])
    if x['provider'] not in ('anthropic', ''):
        pk, p = x['provider'], PR['default']  # gemini/chatweb/locali: nessun prezzo nel listino del ledger
    costo = (inp * p['cache_write'] + cr * p['cache_read'] + out * p['output']) / 1e6
    n_eff, n_comm, n_doc = int(x['n_eff']), int(x['n_comm']), int(x['n_doc'])
    if x['status'] in ('cancelled',) and inp + cr + out == 0:
        classe = 'annullato senza token'
    elif x['status'] == 'failed':
        classe = 'fallito'
    elif not x['issue']:
        classe = 'senza ticket (orfano)' if n_eff + n_doc == 0 else 'senza ticket con azioni'
    elif n_eff + n_doc == 0:
        classe = 'vuoto (nessuna azione)'
    elif n_eff == n_comm and n_doc == 0:
        classe = 'solo commento'
    else:
        classe = 'con azioni concrete'
    prima, dopo, blk = NETTO.get(x['id'], ('(nessuno)', '', False))
    prima_eff = 'todo' if prima == '(nessuno)' else prima
    cambio = bool(dopo) and dopo != prima_eff
    if x['day'] < '2026-11-04':
        esito = 'non misurabile (prima del 04/11, nessuna traccia azioni)'
    elif classe in ('annullato senza token', 'fallito'):
        esito = classe
    elif not x['issue']:
        esito = 'senza ticket'
    elif int(x['n_new']) + int(x['n_file']) + n_doc > 0:
        esito = 'produzione (ticket, file, documenti)'
    elif cambio or blk:
        esito = 'avanzamento (stato o bloccanti cambiati)'
    elif n_comm > 0:
        esito = 'a vuoto: solo commento, stato invariato'
    else:
        esito = 'a vuoto: nessuna azione'
    if esito.startswith('a vuoto') or esito == 'senza ticket':
        VUOTI_IDS.write(f"{x['id']}\t{esito}\t{x['reason']}\t{ag}\t{x['day']}\t{prima_eff}\t{dopo}\n")
    if x['issue']:
        cl, src = cliente_ticket(x['issue'])
    else:
        cl, src = None, None
    if not cl and ag in AGENTE_CLIENTE:
        cl, src = AGENTE_CLIENTE[ag], 'agente dedicato (STIMA)'
    if not cl:
        proj = I.get(x['issue'], {}).get('project', '') if x['issue'] else ''
        cl, src = ('pragmakreative (interno)', 'progetto interno') if proj in INTERNI else ('non attribuito', 'nessuna')
    tt = tipo_ticket(x['issue']) if x['issue'] else None
    tsrc = 'file allegati al ticket' if tt else 'reparto agente (IPOTESI)'
    tt = tt or tipo_agente(ag, sett)
    m = collections.Counter(run=1, cache_scritta=inp, cache_letta=cr, output=out, costo_usd_milli=round(costo * 1000),
                            durata_s=max(int(x['dur']), 0), fresche=int(x['fresh'] == 'true'))
    tot.update(m)
    for k, v in [('giorno', x['day']), ('agente', ag), ('reparto', rep), ('settore', sett), ('cliente', cl), ('fonte_cliente', src),
                 ('tipo', tt), ('fonte_tipo', tsrc), ('modello', pk), ('motivo', x['reason'] or '(nessuno)'),
                 ('origine', x['source']), ('stato', x['status']), ('classe', classe), ('provider', x['provider'] or '(vuoto)'), ('esito', esito)]:
        dims[k][v].update(m)
        cross[(k, v, esito)].update(m)
    if esito.startswith('a vuoto') or esito == 'senza ticket':
        vuoti_motivo_agente[(esito, x['reason'] or '(nessuno)', ag)] += 1

# verifica coerenza: ogni dimensione somma al totale
for k, d in dims.items():
    s = collections.Counter()
    for v in d.values():
        s.update(v)
    for metr in ('run', 'cache_scritta', 'cache_letta', 'output', 'costo_usd_milli'):
        assert s[metr] == tot[metr], (k, metr, s[metr], tot[metr])
print('COERENZA OK: ogni dimensione somma al totale', dict(tot))

out = {'totale': dict(tot), 'dimensioni': {k: {v: dict(c) for v, c in d.items()} for k, d in dims.items()},
       'incrocio': [{'dim': a, 'val': b, 'classe': c, **dict(m)} for (a, b, c), m in cross.items()],
       'vuoti_motivo_agente': [{'classe': a, 'motivo': b, 'agente': c, 'n': n} for (a, b, c), n in vuoti_motivo_agente.most_common(300)],
       'prezzi': {k: PR[k] for k in ('fable', 'opus', 'sonnet', 'haiku', 'claude')}}
json.dump(out, open(D + 'stats.json', 'w'), ensure_ascii=False)
