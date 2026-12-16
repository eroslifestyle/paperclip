-- Esito prove 16/12 per agente: video (Sonnet dalle 20:38) e avvio leggero (dal riavvio 19:55).
-- Uso: bash pq.sh -A -F ' | ' -f prove-agenti.sql
with f(nome, da, a) as (values
  ('1) 07-13/12', '2026-12-07 00:00+01'::timestamptz, '2026-12-14 00:00+01'::timestamptz),
  ('2) 16/12 prima prova', '2026-12-16 00:00+01'::timestamptz, '2026-12-16 19:55+01'::timestamptz),
  ('3) 16/12 dopo prova', '2026-12-16 20:38+01'::timestamptz, least(now(), '2026-12-17 00:00+01'::timestamptz)),
  ('4) 17/12 intero', '2026-12-17 00:00+01'::timestamptz, least(now(), '2026-12-18 00:00+01'::timestamptz))),
r as (select f.nome, f.da, f.a, ag.name agente, h.status, lower(coalesce(h.usage_json->>'model','')) m,
  coalesce((h.usage_json->>'inputTokens')::numeric,0) cw, coalesce((h.usage_json->>'cachedInputTokens')::numeric,0) cr,
  coalesce((h.usage_json->>'outputTokens')::numeric,0) o
  from f join heartbeat_runs h on h.started_at>=f.da and h.started_at<f.a join agents ag on ag.id=h.agent_id
  where ag.name in ('VideoEditor','MotionDesigner','Sabrina','Greta','Medico')),
p as (select *, case when m like '%opus%' then 18.75 when m like '%sonnet%' then 3.75 when m like '%haiku%' then 1.25 when m like '%fable%' then 12.5 else 0 end pw,
  case when m like '%opus%' then 1.5 when m like '%sonnet%' then 0.3 when m like '%haiku%' then 0.1 when m like '%fable%' then 1 else 0 end pr,
  case when m like '%opus%' then 75 when m like '%sonnet%' then 15 when m like '%haiku%' then 5 when m like '%fable%' then 50 else 0 end po from r)
select agente, nome periodo, count(*) run, round(extract(epoch from (a-da))/3600,1) ore,
 round(sum(cw*pw+cr*pr+o*po)/1e6/(extract(epoch from (a-da))/3600),1) usd_ora,
 round(sum(cw*pw+cr*pr+o*po)/1e6/nullif(count(*),0),2) usd_run,
 round(avg(cw)/1e3) input_k_run, round(avg(cr)/1e6,2) cache_m_run,
 sum(case when status='failed' then 1 else 0 end) falliti, string_agg(distinct split_part(m,'[',1), ',') modelli
from p group by agente, nome, da, a order by agente, nome;
