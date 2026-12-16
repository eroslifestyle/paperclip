create temp table t(id uuid);
\copy t from '/tmp/analisi-pc/ids_sc.txt'
\copy (select c.created_by_run_id, length(c.body), translate(left(c.body,500), chr(9)||chr(10)||chr(13), '   ') from issue_comments c join t on t.id=c.created_by_run_id) to '/tmp/analisi-pc/comm_sc.tsv'
