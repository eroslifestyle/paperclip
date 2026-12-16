-- prove-agenti corretto: listino 5.5 (costi.py gestionale), Opus cache 1h stimata, finestre per agente, ore attive, run a zero token esclusi dalle medie
set timezone='Europe/Rome';
with ag(agente, da_prova) as (values ('VideoEditor','2026-12-16 20:38+01'::timestamptz),('MotionDesigner','2026-12-16 20:38+01'),
   ('Sabrina','2026-12-16 19:55+01'),('Greta','2026-12-16 19:55+01'),('Medico','2026-12-16 19:55+01')),
f as (select agente, nome, da, a from ag cross join lateral (values
  ('1) 07-13/12', '2026-12-07 00:00+01'::timestamptz, '2026-12-14 00:00+01'::timestamptz),
  ('2a) 16/12 00:00-prova', '2026-12-16 00:00+01', da_prova),
  ('2b) 16/12 15:18-19:55 (base 29,2/25,6)', '2026-12-16 15:18+01', '2026-12-16 19:55+01'),
  ('3) 16/12 dopo prova', da_prova, least(now(), '2026-12-17 00:00+01')),
  ('4) 17/12', '2026-12-17 00:00+01', least(now(), '2026-12-18 00:00+01'))) v(nome, da, a) where a > da),
r as (select f.*, h.status, h.started_at s, least(coalesce(h.finished_at, now()), f.a) e, lower(coalesce(h.usage_json->>'model','')) m,
  coalesce((h.usage_json->>'inputTokens')::numeric,0) cw, coalesce((h.usage_json->>'cachedInputTokens')::numeric,0) cr,
  coalesce((h.usage_json->>'outputTokens')::numeric,0) o, coalesce((h.usage_json->>'costUsd')::numeric,0) cli
  from f join agents a on a.name=f.agente join heartbeat_runs h on h.agent_id=a.id and h.started_at>=f.da and h.started_at<f.a),
p as (select *, (cw+cr+o)>0 tok,
  case when m like '%haiku-4-5%' then cw*1.25+cr*0.1+o*5 when m like '%opus%' then cw*6.64+cr*0.2+o*20
       when m like '%sonnet%' then cw*2.5+cr*0.1+o*10 when m like '%haiku%' then cw*0.125+cr*0.01+o*0.5
       when m like '%fable%' then cw*12.5+cr*0.25+o*50 else 0 end/1e6 usd from r)
select agente, nome periodo, count(*) run, count(*) filter (where tok) run_tok, round(extract(epoch from (a-da))/3600,2) ore,
 round(extract(epoch from (select sum(upper(x)-lower(x)) from unnest(range_agg(tstzrange(s, greatest(e,s)))) x))/3600,2) ore_attive,
 round(sum(usd),1) usd, round(sum(usd)/(extract(epoch from (a-da))/3600),2) usd_ora,
 round(sum(usd)/nullif(extract(epoch from (select sum(upper(x)-lower(x)) from unnest(range_agg(tstzrange(s, greatest(e,s)))) x))/3600,0),2) usd_ora_attiva,
 round(sum(cli)/(extract(epoch from (a-da))/3600),2) cli_ora,
 round(sum(usd)/nullif(count(*) filter (where tok),0),3) usd_run, round(avg(cw) filter (where tok)/1e3) input_k_run,
 sum(case when status='failed' then 1 else 0 end) falliti, string_agg(distinct nullif(split_part(m,'[',1),''), ',') modelli
from p group by agente, nome, da, a order by agente, nome;
