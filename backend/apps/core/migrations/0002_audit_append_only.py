"""The database refuses to change or remove audit rows (D-052, architecture §5).

No TRUNCATE trigger: the test runner and `flush` empty tables that way.
"""

from django.db import migrations

CREATE = """
CREATE FUNCTION core_auditevent_refuse() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'The audit log is append-only: % is not allowed.', TG_OP;
END;
$$;

CREATE TRIGGER core_auditevent_no_update
    BEFORE UPDATE ON core_auditevent
    FOR EACH ROW EXECUTE FUNCTION core_auditevent_refuse();

CREATE TRIGGER core_auditevent_no_delete
    BEFORE DELETE ON core_auditevent
    FOR EACH ROW EXECUTE FUNCTION core_auditevent_refuse();
"""

DROP = """
DROP TRIGGER core_auditevent_no_delete ON core_auditevent;
DROP TRIGGER core_auditevent_no_update ON core_auditevent;
DROP FUNCTION core_auditevent_refuse();
"""


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]

    operations = [migrations.RunSQL(sql=CREATE, reverse_sql=DROP)]
