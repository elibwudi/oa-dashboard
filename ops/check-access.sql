SET NOCOUNT ON;
SET LOCK_TIMEOUT 5000;
-- 核查有效权限，不做试写。每次正式提取前重新检查。
IF USER_NAME() = 'dbo' OR IS_SRVROLEMEMBER('sysadmin') = 1
   OR IS_MEMBER('db_owner') = 1 OR IS_MEMBER('db_datawriter') = 1
   OR HAS_PERMS_BY_NAME(NULL, NULL, 'CONTROL SERVER') = 1
   OR EXISTS (SELECT 1 FROM sys.fn_my_permissions(NULL,'DATABASE')
              WHERE permission_name IN ('INSERT','UPDATE','DELETE','CONTROL','ALTER','CREATE TABLE',
                                        'ALTER ANY ROLE','ALTER ANY USER','ALTER ANY SCHEMA','TAKE OWNERSHIP'))
   OR EXISTS (SELECT 1 FROM sys.fn_my_permissions('dbo','SCHEMA')
              WHERE permission_name IN ('INSERT','UPDATE','DELETE','CONTROL','ALTER','TAKE OWNERSHIP'))
   OR EXISTS (SELECT 1 FROM sys.objects o
              CROSS APPLY sys.fn_my_permissions(QUOTENAME(SCHEMA_NAME(o.schema_id))+'.'+QUOTENAME(o.name),'OBJECT') p
              WHERE o.is_ms_shipped=0 AND o.type IN ('U','V')
              AND p.permission_name IN ('INSERT','UPDATE','DELETE','CONTROL','ALTER','TAKE OWNERSHIP'))
    THROW 51012, 'Write or administrative access detected', 1;

-- 仅编译涉及的字段，不读取人员账号、意见或文档正文。
SELECT TOP (0) fd_id,fd_status,doc_status,fd_ended_time,fd_model_name,fd_model_id,fd_template_model_id,
    fd_creator_id,doc_delete_flag,fd_parentid FROM dbo.lbpm_process;
SELECT TOP (0) fd_process_id,fd_finish_date,fd_activity_type,fd_status,fd_start_date,
    fd_handler_id,fd_node_id FROM dbo.lbpm_history_workitem;
SELECT TOP (0) fd_main_doc_id,fd_start_time FROM dbo.db_flowstat_flow_doc;
SELECT TOP (0) fd_id,fd_department_id FROM dbo.km_review_main;
SELECT TOP (0) fd_id,fd_name FROM dbo.km_review_template;
SELECT TOP (0) fd_id,fd_name,fd_parentid,fd_org_type FROM dbo.sys_org_element;
SELECT TOP (0) fd_process_id,fd_start_date,fd_expected_id,fd_node_id,fd_activity_type,fd_status
    FROM dbo.lbpm_workitem;
SELECT TOP (0) fd_id,fd_fact_node_name FROM dbo.lbpm_node;
SELECT TOP (0) fd_id,fd_fact_node_name FROM dbo.lbpm_history_node;
