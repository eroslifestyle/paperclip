set timezone='Europe/Rome';
with f(nome, da, a) as (
 select to_char(d,'DD/MM Dy'), d, d+interval '1 day' from generate_series('2026-12-07 00:00+01'::timestamptz,'2026-12-13 00:00+01','1 day') d
 union all values ('16/12 15:18-19:55 dopo fix', '2026-12-16 15:18+01'::timestamptz, '2026-12-16 19:55+01'::timestamptz)
 union all values ('16/12 19:55-ora dopo riavvio', '2026-12-16 19:55+01'::timestamptz, least(now(), '2026-12-17 00:00+01'::timestamptz))
 union all values ('17/12 Thu', '2026-12-17 00:00+01'::timestamptz, least(now(), '2026-12-18 00:00+01'::timestamptz))),
r as (select f.nome, f.da, f.a, h.id, h.status, lower(coalesce(h.usage_json->>'model','')) m,
  coalesce((h.usage_json->>'inputTokens')::numeric,0) cw, coalesce((h.usage_json->>'cachedInputTokens')::numeric,0) cr,
  coalesce((h.usage_json->>'outputTokens')::numeric,0) o, coalesce((h.usage_json->>'costUsd')::numeric,0) cli,
  h.finished_at is null in_corso
  from f join heartbeat_runs h on h.started_at>=f.da and h.started_at<f.a where f.a > f.da),
p as (select *, (cw+cr+o)>0 tok,
  case when m like '%haiku-4-5%' then cw*1.25+cr*0.1+o*5 when m like '%opus%' then cw*6.64+cr*0.2+o*20
       when m like '%sonnet%' then cw*2.5+cr*0.1+o*10 when m like '%haiku%' then cw*0.125+cr*0.01+o*0.5
       when m like '%fable%' then cw*12.5+cr*0.25+o*50 else 0 end/1e6 usd from r)
select nome, round(extract(epoch from (a-da))/3600,2) ore, count(*) run, count(*) filter (where tok) run_tok, count(*) filter (where in_corso) in_corso,
 round(count(*) filter (where tok)/(extract(epoch from (a-da))/3600),1) run_ora,
 round(sum(cw)/1e6/(extract(epoch from (a-da))/3600),2) cw_ora, round(sum(cr)/1e6/(extract(epoch from (a-da))/3600),1) cr_ora,
 round(sum(usd)/(extract(epoch from (a-da))/3600),1) usd_ora, round(sum(cli)/(extract(epoch from (a-da))/3600),1) cli_ora, round(sum(usd)) usd_tot,
 round(sum(usd)/nullif(count(*) filter (where tok),0),3) usd_run,
 sum(case when status='failed' then 1 else 0 end) falliti,
 round(100.0*sum(case when m like '%opus%' then usd else 0 end)/nullif(sum(usd),0)) pct_opus,
 round(100.0*count(*) filter (where tok and exists(select 1 from issue_comments c where c.created_by_run_id=p.id
   and c.body ~* 'nessuna azione|niente da fare|nulla da fare|nessuna novit'))/nullif(count(*) filter (where tok),0),1) pct_na
from p group by nome, da, a order by da;
