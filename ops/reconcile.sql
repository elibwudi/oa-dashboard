-- 按源表独立计数。请替换示例日期，包含起始日，不包含结束日。
DECLARE @start date = '20250601', @end date = '20250701';
WITH submissions AS (
    SELECT fd_process_id, MIN(fd_finish_date) AS sent
    FROM dbo.lbpm_history_workitem
    WHERE fd_activity_type = 'draftWorkitem' AND fd_status = '30'
    GROUP BY fd_process_id
), base AS (
    SELECT p.fd_id, p.fd_model_name, p.fd_status, p.doc_status, p.fd_ended_time, s.sent
    FROM dbo.lbpm_process p
    LEFT JOIN submissions s ON s.fd_process_id = p.fd_id
    WHERE p.fd_parentid IS NULL AND p.doc_delete_flag = 0
      AND p.fd_status IN ('20','30') AND p.doc_status IN ('11','20','30')
), pending AS (
    SELECT w.fd_process_id, COUNT(DISTINCT w.fd_id) AS items
    FROM dbo.lbpm_workitem w
    WHERE w.fd_activity_type = 'reviewWorkitem' AND w.fd_status = '20'
    GROUP BY w.fd_process_id
), done AS (
    SELECT fd_process_id, COUNT(DISTINCT fd_id) AS items
    FROM dbo.lbpm_history_workitem
    WHERE fd_activity_type = 'reviewWorkitem' AND fd_status = '30'
      AND fd_finish_date >= @start AND fd_finish_date < @end
    GROUP BY fd_process_id
)
SELECT COUNT(*) AS processes,
       COUNT(CASE WHEN b.sent >= @start AND b.sent < @end THEN 1 END) AS sent_by_draft,
       COUNT(CASE WHEN b.sent IS NULL THEN 1 END) AS needs_start_fallback,
       COUNT(CASE WHEN b.fd_status='30' AND b.fd_ended_time >= @start AND b.fd_ended_time < @end THEN 1 END) AS completed,
       AVG(CASE WHEN b.fd_status='30' AND b.fd_ended_time >= @start AND b.fd_ended_time < @end AND b.fd_ended_time >= b.sent
                THEN DATEDIFF_BIG(second,b.sent,b.fd_ended_time)/3600.0 END) AS hours_by_draft,
       SUM(d.items) AS handled, SUM(w.items) AS pending, COUNT(w.items) AS pending_flows,
       COUNT(CASE WHEN w.items > 1 THEN 1 END) AS multiple_flows,
       SUM(CASE WHEN w.items > 1 THEN w.items ELSE 0 END) AS multiple_items,
       SUM(CASE WHEN b.fd_model_name LIKE '%.KmImissiveReceiveMain' THEN w.items ELSE 0 END) AS incoming_items
FROM base b
LEFT JOIN pending w ON w.fd_process_id=b.fd_id AND b.fd_status='20' AND b.doc_status='20'
LEFT JOIN done d ON d.fd_process_id=b.fd_id;
