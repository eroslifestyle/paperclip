with f(nome, da, a) as (
 select to_char(d,'DD/MM Dy'), d, d+interval '1 day' from generate_series('2026-12-07 00:00+01'::timestamptz,'2026-12-13 00:00+01','1 day') d
 union all values ('16/12 15:18-19:55 dopo fix', '2026-12-16 15:18+01'::timestamptz, '2026-12-16 19:55+01'::timestamptz)
 union all values ('16/12 19:55-ora dopo riavvio', '2026-12-16 19:55+01'::timestamptz, least(now(), '2026-12-17 00:00+01'::timestamptz))
 union all values ('17/12 Thu intero', '2026-12-17 00:00+01'::timestamptz, '2026-12-18 00:00+01'::timestamptz)),
r as (select f.nome, f.da, f.a, h.id, h.status, lower(coalesce(h.usage_json->>'model','')) m,
  coalesce((h.usage_json->>'inputTokens')::numeric,0) cw, coalesce((h.usage_json->>'cachedInputTokens')::numeric,0) cr, coalesce((h.usage_json->>'outputTokens')::numeric,0) o
  from f join heartbeat_runs h on h.started_at>=f.da and h.started_at<f.a),
p as (select *, case when m like '%opus%' then 18.75 when m like '%sonnet%' then 3.75 when m like '%haiku%' then 1.25 when m like '%fable%' then 12.5 else 0 end pw,
  case when m like '%opus%' then 1.5 when m like '%sonnet%' then 0.3 when m like '%haiku%' then 0.1 when m like '%fable%' then 1 else 0 end pr,
  case when m like '%opus%' then 75 when m like '%sonnet%' then 15 when m like '%haiku%' then 5 when m like '%fable%' then 50 else 0 end po from r)
select nome, count(*) run, round(count(*)/(extract(epoch from (a-da))/3600),1) run_ora,
 round(sum(cw)/1e6/(extract(epoch from (a-da))/3600),2) cw_ora, round(sum(cr)/1e6/(extract(epoch from (a-da))/3600),1) cr_ora,
 round(sum(cw*pw+cr*pr+o*po)/1e6/(extract(epoch from (a-da))/3600),1) usd_ora, round(sum(cw*pw+cr*pr+o*po)/1e6) usd_tot,
 round(sum(cw*pw+cr*pr+o*po)/1e6/nullif(count(*),0),2) usd_run,
 sum(case when status='failed' then 1 else 0 end) falliti,
 round(100.0*sum(case when m like '%opus%' then cw*pw+cr*pr+o*po else 0 end)/nullif(sum(cw*pw+cr*pr+o*po),0)) pct_opus,
 round(100.0*sum(case when exists(select 1 from issue_comments c where c.created_by_run_id=p.id and c.body ~* 'nessuna azione|niente da fare|nulla da fare|nessuna novit') then 1 else 0 end)/nullif(count(*),0),1) pct_na
from p group by nome, da, a order by da;
