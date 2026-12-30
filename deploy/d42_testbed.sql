-- DOQL query for d42_testbed.py. Must return: name, mgmt_ip, os_name (required); site, role (optional).
-- This is a starting point: adjust the filters to how your Device42 marks managed network devices
-- (tags, service level, device type, custom fields) and where the management IP is recorded.
-- The view and column names below are UNTESTED: confirm each one in your Device42 DOQL viewer
-- (or its schema documentation) before using this, then run: d42_testbed.py --dry-run
SELECT
    d.name                         AS name,
    host(ip.ip_address)            AS mgmt_ip,
    d.os_name                      AS os_name,
    b.name                         AS site,
    d.service_level                AS role
FROM view_device_v1 d
JOIN view_ipaddress_v1 ip  ON ip.device_fk = d.device_pk
LEFT JOIN view_building_v1 b ON b.building_pk = d.calculated_building_fk
WHERE d.network_device = true
  AND d.in_service = true
  AND ip.label ILIKE '%mgmt%'          -- TODO: how is the management IP identified?
ORDER BY d.name;
