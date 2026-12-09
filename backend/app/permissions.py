# The live provider map contains only file IDs and versions visible to this
# particular Google identity. Drive never inherits local ownership or role grants.
AUTHORIZED = """
    WITH current_user_row AS (
        SELECT id FROM users WHERE id = %(user_id)s AND active
    ), current_roles AS (
        SELECT ur.role FROM user_roles ur JOIN current_user_row u ON ur.user_id = u.id
    ), authorized AS MATERIALIZED (
        SELECT d.id, d.title, d.source, d.created_at, d.updated_at, d.version
        FROM documents d CROSS JOIN current_user_row u
        WHERE (
            d.source = 'drive'
            AND d.source_version = (%(live_drive)s::jsonb ->> d.external_id)
        ) OR (
            d.source <> 'drive'
            AND NOT EXISTS (
                SELECT 1 FROM document_permissions p JOIN current_roles r ON p.role = r.role
                WHERE p.document_id = d.id AND NOT p.can_read
            )
            AND (
                d.owner_id = u.id OR EXISTS (
                    SELECT 1 FROM document_permissions p JOIN current_roles r ON p.role = r.role
                    WHERE p.document_id = d.id AND p.can_read
                )
            )
        )
    )
"""
