with w(nome,da,a) as (values
 ('07-13/12', timestamptz '2026-12-07 00:00+01', timestamptz '2026-12-14 00:00+01'),
 ('13/12', '2026-12-13 00:00+01','2026-12-14 00:00+01'),
 ('16/12 15:18-19:55','2026-12-16 15:18+01','2026-12-16 19:55+01'),
 ('16/12 19:55-24','2026-12-16 19:55+01','2026-12-17 00:00+01'),
 ('17/12','2026-12-17 00:00+01', now()))
select nome, round(extract(epoch from (a-da))/3600,2) ore, count(*) run,
 round(sum((usage_json->>'inputTokens')::numeric)/1e6/ (extract(epoch from (a-da))/3600),2) in_nuovi_M_h,
 round(sum((usage_json->>'cachedInputTokens')::numeric)/1e6/ (extract(epoch from (a-da))/3600),2) cache_letta_M_h,
 round(sum((usage_json->>'outputTokens')::numeric)/1e6/ (extract(epoch from (a-da))/3600),3) out_M_h,
 round(sum(coalesce((usage_json->>'inputTokens')::numeric,0)+coalesce((usage_json->>'cachedInputTokens')::numeric,0)+coalesce((usage_json->>'outputTokens')::numeric,0))/1e6/ (extract(epoch from (a-da))/3600),2) tot_M_h,
 round(avg(coalesce((usage_json->>'inputTokens')::numeric,0)+coalesce((usage_json->>'cachedInputTokens')::numeric,0)+coalesce((usage_json->>'outputTokens')::numeric,0)) filter (where (usage_json->>'outputTokens')::numeric>0)/1e3) tot_k_per_run
from w join heartbeat_runs h on h.created_at>=w.da and h.created_at<w.a and h.status not in ('queued','running')
group by nome,da,a order by da;
