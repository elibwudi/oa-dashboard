SET NOCOUNT ON;
SET DEADLOCK_PRIORITY LOW;
SET LOCK_TIMEOUT 5000;
-- @cutoff 由连接程序绑定。当前工作项只读取一次，保持两份结果一致。
SELECT w.fd_process_id,w.fd_start_date,w.fd_expected_id,n.fd_fact_node_name
INTO #pending
FROM dbo.lbpm_workitem w
JOIN dbo.lbpm_node n ON n.fd_id=w.fd_node_id
WHERE w.fd_activity_type='reviewWorkitem' AND w.fd_status='20';

-- 首次起草办结代表提交。仅在缺少起草历史时使用内置统计的最早启动时间。
WITH draft AS (
    SELECT fd_process_id, MIN(fd_finish_date) AS submitted
    FROM dbo.lbpm_history_workitem
    WHERE fd_activity_type = 'draftWorkitem' AND fd_status = '30'
    GROUP BY fd_process_id
), stats AS (
    SELECT fd_main_doc_id, MIN(fd_start_time) AS started
    FROM dbo.db_flowstat_flow_doc
    GROUP BY fd_main_doc_id
)
SELECT p.fd_id, p.fd_status, p.doc_status,
       COALESCE(draft.submitted, stats.started) AS submitted,
       CASE WHEN p.fd_status = '30' AND p.doc_status = '30' THEN p.fd_ended_time END AS finished,
       COALESCE(dept.fd_name, N'未归属') AS origin,
       CASE p.fd_model_name
         WHEN 'com.landray.kmss.km.review.model.KmReviewMain' THEN COALESCE(t.fd_name, N'其他审批')
         WHEN 'com.landray.kmss.km.imissive.model.KmImissiveReceiveMain' THEN N'公文收文'
         WHEN 'com.landray.kmss.km.imissive.model.KmImissiveSendMain' THEN N'公文发文'
         WHEN 'com.landray.kmss.sys.news.model.SysNewsMain' THEN N'新闻发布'
         WHEN 'com.landray.kmss.km.institution.model.KmInstitutionKnowledge' THEN N'制度发布'
         WHEN 'com.landray.kmss.km.imeeting.model.KmImeetingMain' THEN N'会议申请'
         WHEN 'com.landray.kmss.km.imeeting.model.KmImeetingSummary' THEN N'会议纪要'
         ELSE N'其他文档'
       END AS template
INTO #flows
FROM dbo.lbpm_process p
LEFT JOIN draft ON draft.fd_process_id = p.fd_id
LEFT JOIN stats ON stats.fd_main_doc_id = p.fd_id
LEFT JOIN dbo.km_review_main r ON r.fd_id = p.fd_model_id
    AND p.fd_model_name = 'com.landray.kmss.km.review.model.KmReviewMain'
LEFT JOIN dbo.km_review_template t ON t.fd_id = p.fd_template_model_id
LEFT JOIN dbo.sys_org_element creator ON creator.fd_id = p.fd_creator_id
LEFT JOIN dbo.sys_org_element dept ON dept.fd_id = COALESCE(r.fd_department_id, creator.fd_parentid)
    AND dept.fd_org_type = 2
WHERE p.doc_delete_flag = 0 AND p.fd_parentid IS NULL
    AND p.fd_status IN ('20','30') AND p.doc_status IN ('11','20','30');

CREATE UNIQUE CLUSTERED INDEX flow_id ON #flows(fd_id);
SELECT CONVERT(char(10), submitted, 23), CONVERT(char(10), finished, 23),
       DATEDIFF(second, submitted, finished) / 3600.0, origin, template,
       CASE WHEN f.fd_status = '20' AND f.doc_status = '20' AND EXISTS (
           SELECT 1 FROM #pending w WHERE w.fd_process_id=f.fd_id
       ) THEN 1 ELSE 0 END
FROM #flows f;

-- 当前按预计处理人归属，历史按实际处理人归属。只提取匿名编号。
WITH work AS (
    SELECT w.fd_process_id, w.fd_start_date, w.fd_finish_date,
           w.fd_handler_id AS person, n.fd_fact_node_name AS node
    FROM dbo.lbpm_history_workitem w
    JOIN dbo.lbpm_history_node n ON n.fd_id = w.fd_node_id
    WHERE w.fd_activity_type = 'reviewWorkitem' AND w.fd_status = '30'
      AND w.fd_handler_id IS NOT NULL AND w.fd_finish_date IS NOT NULL
    UNION ALL
    SELECT fd_process_id, fd_start_date, NULL, fd_expected_id, fd_fact_node_name FROM #pending
)
SELECT CONVERT(char(10), w.fd_finish_date, 23),
       DATEDIFF(second, w.fd_start_date, COALESCE(w.fd_finish_date, @cutoff)) / 3600.0,
       f.origin, COALESCE(dept.fd_name, N'未归属'),
       CASE WHEN w.person IS NOT NULL THEN CONCAT('P', DENSE_RANK() OVER(ORDER BY w.person)) END,
       f.template, COALESCE(w.node, N'未命名节点')
FROM work w
JOIN #flows f ON f.fd_id = w.fd_process_id
LEFT JOIN dbo.sys_org_element handler ON handler.fd_id = w.person
LEFT JOIN dbo.sys_org_element dept ON dept.fd_id = handler.fd_parentid AND dept.fd_org_type = 2
WHERE w.fd_finish_date IS NOT NULL OR (f.fd_status = '20' AND f.doc_status = '20');
