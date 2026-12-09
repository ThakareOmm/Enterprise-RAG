from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from ..db import audit, create_user, replace_roles
from psycopg.types.json import Jsonb

from ..dependencies import actor, database, identity
from ..permissions import AUTHORIZED

router = APIRouter(prefix="/admin", tags=["Administration"])
Role = Literal["Admin", "Employee", "Developer", "HR"]


class UserUpdate(BaseModel):
    roles: list[Role] = Field(min_length=1, max_length=4)
    active: bool = True


class UserCreate(UserUpdate):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=256)


class Policy(BaseModel):
    document_id: UUID
    role: Role
    can_read: bool | None


class OwnerUpdate(BaseModel):
    owner_id: int = Field(gt=0, lt=2**63)


@router.get("/users")
def users(session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True)
    return conn.execute(
        """SELECT id, email, active,
           ARRAY(SELECT role FROM user_roles WHERE user_id = users.id ORDER BY role) AS roles
           FROM users ORDER BY email""",
    ).fetchall()


@router.post("/users", status_code=201)
def add_user(body: UserCreate, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True, write=True)
    user_id = session.user_id
    email = body.email.strip().lower()
    if email.count("@") != 1 or not all(email.split("@")) or any(char.isspace() for char in email) or chr(0) in email:
        raise HTTPException(422, "Enter a valid email address.")
    roles = sorted(set(body.roles))
    try:
        created = create_user(conn, email, body.password, roles)
    except UniqueViolation:
        raise HTTPException(409, "That account already exists.") from None
    if not body.active:
        conn.execute("UPDATE users SET active = false WHERE id = %s", (created,))
    audit(conn, "user.created", user_id, target_user_id=created, roles=roles, active=body.active)
    return {"id": created, "email": email, "roles": roles, "active": body.active}


@router.patch("/users/{target_id}")
def update_user(target_id: int, body: UserUpdate, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True, write=True)
    user_id = session.user_id
    roles = sorted(set(body.roles))
    if target_id == user_id and (not body.active or "Admin" not in roles):
        raise HTTPException(409, "You must keep your own admin account active.")
    updated = conn.execute(
        "UPDATE users SET active = %s WHERE id = %s RETURNING id, email, active", (body.active, target_id),
    ).fetchone()
    if not updated:
        raise HTTPException(404, "Account unavailable.")
    if not body.active:
        conn.execute("DELETE FROM auth_sessions WHERE user_id = %s", (target_id,))
    replace_roles(conn, target_id, roles)
    audit(conn, "user.updated", user_id, target_user_id=target_id, roles=roles, active=body.active)
    return updated | {"roles": roles}


@router.get("/documents")
def catalog(session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True)
    user_id = session.user_id
    return conn.execute(
        AUTHORIZED + """
        SELECT d.id, a.title, d.source, d.created_at, d.updated_at, d.version, d.owner_id, COALESCE(
            (SELECT jsonb_object_agg(p.role, p.can_read) FROM document_permissions p WHERE p.document_id = d.id),
            '{}'::jsonb
        ) AS permissions
        FROM documents d LEFT JOIN authorized a ON a.id = d.id
        WHERE d.source <> 'drive'
        ORDER BY d.created_at DESC, d.id
        """,
        {"user_id": user_id, "live_drive": Jsonb({})},
    ).fetchall()


@router.patch("/documents/{document_id}/owner")
def transfer(document_id: UUID, body: OwnerUpdate, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True, write=True)
    user_id = session.user_id
    owner = conn.execute("SELECT id FROM users WHERE id = %s AND active", (body.owner_id,)).fetchone()
    if not owner:
        raise HTTPException(404, "Active owner unavailable.")
    updated = conn.execute(
        "UPDATE documents SET owner_id = %s WHERE id = %s AND source <> 'drive' RETURNING id",
        (body.owner_id, document_id),
    ).fetchone()
    if not updated:
        raise HTTPException(404, "Document unavailable.")
    audit(conn, "document.owner_updated", user_id, document_id=str(document_id), owner_id=body.owner_id)
    return {"saved": True}


@router.post("/permissions")
def update_policy(body: Policy, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True, write=True)
    user_id = session.user_id
    if not conn.execute(
        "SELECT 1 FROM documents WHERE id = %s AND source <> 'drive'", (body.document_id,),
    ).fetchone():
        raise HTTPException(404, "Document unavailable.")
    if body.can_read is None:
        conn.execute(
            "DELETE FROM document_permissions WHERE document_id = %s AND role = %s", (body.document_id, body.role),
        )
    else:
        conn.execute(
            """INSERT INTO document_permissions (document_id, role, can_read) VALUES (%s, %s, %s)
               ON CONFLICT (document_id, role) DO UPDATE SET can_read = excluded.can_read""",
            (body.document_id, body.role, body.can_read),
        )
    audit(conn, "permission.updated", user_id, document_id=str(body.document_id), role=body.role, can_read=body.can_read)
    return {"saved": True}


@router.get("/audit-logs")
def audit_logs(session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True)
    return conn.execute(
        "SELECT id, user_id, event_type, detail, created_at FROM audit_logs ORDER BY id DESC LIMIT 100",
    ).fetchall()
