"""تسجيل الإجراءات في سجل التدقيق (مين عمل إيه وامتى)."""

from app.repos import audit as audit_repo
from app.services import context


def record(cur, action, entity, entity_id=None, doc_no="", details=""):
    audit_repo.add(cur, action, entity, entity_id=entity_id, doc_no=doc_no,
                   details=details, user_id=context.user_id(),
                   username=context.username())


def recent(limit=200):
    return audit_repo.recent(limit)


def for_entity(entity, entity_id):
    return audit_repo.for_entity(entity, entity_id)
