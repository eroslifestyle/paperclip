with f(nome, da, a) as (values
 ('13/12 giorno intero (dom)', '2026-12-13 00:00+01'::timestamptz, '2026-12-14 00:00+01'::timestamptz),
 ('14/12 00-19 (lun, prima pausa)', '2026-12-14 00:00+01', '2026-12-14 19:00+01'),
 ('16/12 07-15:17 (prima dei fix)', '2026-12-16 07:00+01', '2026-12-16 15:17+01'),
 ('16/12 15:18-19:55 (dopo fix pomeriggio)', '2026-12-16 15:18+01', '2026-12-16 19:55+01'),
 ('16/12 dalle 19:56 (patch nuove)', '2026-12-16 19:56+01', now())),
r as (select f.nome, f.da, f.a, h.id, h.status, lower(coalesce(h.usage_json->>'model','')) m,
  coalesce((h.usage_json->>'inputTokens')::numeric,0) cw, coalesce((h.usage_json->>'cachedInputTokens')::numeric,0) cr, coalesce((h.usage_json->>'outputTokens')::numeric,0) o
  from f join heartbeat_runs h on h.started_at>=f.da and h.started_at<f.a),
p as (select *, case when m like '%opus%' then 18.75 when m like '%sonnet%' then 3.75 when m like '%haiku%' then 1.25 when m like '%fable%' then 12.5 else 0 end pw,
  case when m like '%opus%' then 1.5 when m like '%sonnet%' then 0.3 when m like '%haiku%' then 0.1 when m like '%fable%' then 1 else 0 end pr,
  case when m like '%opus%' then 75 when m like '%sonnet%' then 15 when m like '%haiku%' then 5 when m like '%fable%' then 50 else 0 end po from r)
select nome, round(extract(epoch from (least(a,now())-da))/3600,1) ore, count(*) run,
 round(count(*)/(extract(epoch from (least(a,now())-da))/3600),1) run_ora,
 round(sum(cw)/1e6/(extract(epoch from (least(a,now())-da))/3600),2) cw_m_ora,
 round(sum(cr)/1e6/(extract(epoch from (least(a,now())-da))/3600),2) cr_m_ora,
 round(sum(cw*pw+cr*pr+o*po)/1e6/(extract(epoch from (least(a,now())-da))/3600),2) usd_ora,
 round(sum(cw*pw+cr*pr+o*po)/1e6/nullif(count(*),0),3) usd_run,
 sum(case when status='failed' then 1 else 0 end) falliti,
 round(100.0*sum(case when exists(select 1 from issue_comments c where c.created_by_run_id=p.id and c.body ~* 'nessuna azione|niente da fare|nulla da fare|nessuna novit') then 1 else 0 end)/nullif(count(*),0),1) pct_na
from p group by nome, da, a order by da;
