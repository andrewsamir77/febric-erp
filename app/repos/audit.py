"""سجل التدقيق: مين عمل إيه وامتى."""

from app import db


def add(cur, action, entity, entity_id=None, doc_no="", details="",
        user_id=None, username=""):
    cur.execute(
        "INSERT INTO audit_log(action, entity, entity_id, doc_no, details, user_id, username) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (action, entity, entity_id, doc_no or "", details or "", user_id, username or ""))


def recent(limit=200):
    return db.query(
        "SELECT ts, username, action, entity, entity_id, doc_no, details "
        "FROM audit_log ORDER BY id DESC LIMIT %s", (limit,))


def for_entity(entity, entity_id):
    return db.query(
        "SELECT ts, username, action, doc_no, details FROM audit_log "
        "WHERE entity = %s AND entity_id = %s ORDER BY id", (entity, entity_id))
