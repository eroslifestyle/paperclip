with w as (
  select aw.id, aw.agent_id, aw.reason, aw.requested_at,
         coalesce(aw.payload->>'issueId') as issue_id
  from agent_wakeup_requests aw
  where aw.requested_at > now() - interval '48 hours'
    and aw.requested_by_actor_type is distinct from 'user'
    and aw.reason in ('issue_disposition_repair','issue_execution_same_name','issue_monitor_due','issue_blocker_stalled','issue_continuation_needed')
), c as (
  select w.id, w.reason,
    (select max(r.finished_at) from heartbeat_runs r
       where r.agent_id = w.agent_id and r.issue_id = w.issue_id::uuid
         and r.status in ('succeeded','failed','cancelled','interrupted','timed_out')
         and r.finished_at is not null and r.finished_at < w.requested_at) as ultimo
  from w where w.issue_id is not null
)
select c.reason, count(*) as totale,
  count(*) filter (where c.ultimo is not null
    and not exists (select 1 from issue_comments ic where ic.issue_id = c.issue_id_uuid and ic.created_at > c.ultimo and ic.deleted_at is null)
    and not exists (select 1 from issues i where i.id = c.issue_id_uuid and i.updated_at > c.ultimo + interval '10 seconds')
  ) as candidati
from (select c2.*, (select issue_id::uuid from w where w.id = c2.id) as issue_id_uuid from c c2) c
group by c.reason order by totale desc;
