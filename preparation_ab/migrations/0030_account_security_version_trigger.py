from django.db import migrations


def create_security_trigger(apps, schema_editor):
    User = apps.get_model('preparation_ab', 'CustomUser')

    table = schema_editor.quote_name(User._meta.db_table)
    vendor = schema_editor.connection.vendor

    if vendor == 'sqlite':

        # Increment security version whenever a
        # security-sensitive account field changes.

        schema_editor.execute(f"""
            CREATE TRIGGER account_security_version_trigger
            AFTER UPDATE OF
                email,
                email_verified,
                password,
                is_active,
                is_staff,
                is_superuser
            ON {table}
            FOR EACH ROW
            WHEN
                OLD.email IS NOT NEW.email
                OR OLD.email_verified IS NOT NEW.email_verified
                OR OLD.password IS NOT NEW.password
                OR OLD.is_active IS NOT NEW.is_active
                OR OLD.is_staff IS NOT NEW.is_staff
                OR OLD.is_superuser IS NOT NEW.is_superuser
            BEGIN
                UPDATE {table}
                SET security_version = OLD.security_version + 1
                WHERE id = NEW.id;
            END;
        """)

        # Prevent security version from decreasing,
        # including saves from stale Django model instances.

        schema_editor.execute(f"""
            CREATE TRIGGER account_security_version_guard
            AFTER UPDATE OF security_version
            ON {table}
            FOR EACH ROW
            WHEN
                NEW.security_version < OLD.security_version
                AND OLD.email IS NEW.email
                AND OLD.email_verified IS NEW.email_verified
                AND OLD.password IS NEW.password
                AND OLD.is_active IS NEW.is_active
                AND OLD.is_staff IS NEW.is_staff
                AND OLD.is_superuser IS NEW.is_superuser
            BEGIN
                UPDATE {table}
                SET security_version = OLD.security_version
                WHERE id = NEW.id;
            END;
        """)

    elif vendor == 'postgresql':

        # PostgreSQL can modify the NEW row directly
        # before the database update is completed.

        schema_editor.execute("""
            CREATE FUNCTION placementhub_security_version_update()
            RETURNS trigger AS $$
            BEGIN
                IF
                    OLD.email IS DISTINCT FROM NEW.email
                    OR OLD.email_verified IS DISTINCT FROM NEW.email_verified
                    OR OLD.password IS DISTINCT FROM NEW.password
                    OR OLD.is_active IS DISTINCT FROM NEW.is_active
                    OR OLD.is_staff IS DISTINCT FROM NEW.is_staff
                    OR OLD.is_superuser IS DISTINCT FROM NEW.is_superuser
                THEN
                    NEW.security_version := OLD.security_version + 1;
                ELSE
                    NEW.security_version := OLD.security_version;
                END IF;

                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
        """)

        schema_editor.execute(f"""
            CREATE TRIGGER account_security_version_trigger
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION placementhub_security_version_update();
        """)

    else:
        raise RuntimeError(
            f'Unsupported database backend for security version: {vendor}'
        )


def remove_security_trigger(apps, schema_editor):
    User = apps.get_model('preparation_ab', 'CustomUser')

    table = schema_editor.quote_name(User._meta.db_table)
    vendor = schema_editor.connection.vendor

    if vendor == 'sqlite':

        schema_editor.execute("""
            DROP TRIGGER IF EXISTS account_security_version_guard;
        """)

        schema_editor.execute("""
            DROP TRIGGER IF EXISTS account_security_version_trigger;
        """)

    elif vendor == 'postgresql':

        schema_editor.execute(f"""
            DROP TRIGGER IF EXISTS account_security_version_trigger
            ON {table};
        """)

        schema_editor.execute("""
            DROP FUNCTION IF EXISTS placementhub_security_version_update();
        """)


class Migration(migrations.Migration):

    dependencies = [
        ('preparation_ab', '0029_customuser_security_version'),
    ]

    operations = [
        migrations.RunPython(
            create_security_trigger,
            remove_security_trigger,
        ),
    ]