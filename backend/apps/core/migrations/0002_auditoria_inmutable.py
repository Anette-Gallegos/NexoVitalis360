from django.db import migrations

SQL_UP = """
CREATE OR REPLACE FUNCTION fn_tb_auditoria_logs_inmutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'TB_AUDITORIA_LOGS es append-only: la operacion % esta prohibida', TG_OP
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_auditoria_no_upd_del ON "TB_AUDITORIA_LOGS";
CREATE TRIGGER trg_auditoria_no_upd_del
    BEFORE UPDATE OR DELETE ON "TB_AUDITORIA_LOGS"
    FOR EACH ROW EXECUTE FUNCTION fn_tb_auditoria_logs_inmutable();

DROP TRIGGER IF EXISTS trg_auditoria_no_truncate ON "TB_AUDITORIA_LOGS";
CREATE TRIGGER trg_auditoria_no_truncate
    BEFORE TRUNCATE ON "TB_AUDITORIA_LOGS"
    FOR EACH STATEMENT EXECUTE FUNCTION fn_tb_auditoria_logs_inmutable();

REVOKE UPDATE, DELETE, TRUNCATE ON "TB_AUDITORIA_LOGS" FROM PUBLIC;
"""

SQL_DOWN = """
DROP TRIGGER IF EXISTS trg_auditoria_no_truncate ON "TB_AUDITORIA_LOGS";
DROP TRIGGER IF EXISTS trg_auditoria_no_upd_del ON "TB_AUDITORIA_LOGS";
DROP FUNCTION IF EXISTS fn_tb_auditoria_logs_inmutable();
"""


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunSQL(SQL_UP, reverse_sql=SQL_DOWN)]