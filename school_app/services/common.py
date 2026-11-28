from datetime import datetime
from school_app.models import AuditLog

def audit(session, user_id, school_id, action, entity, entity_id=None, details=None):
    session.add(AuditLog(
        user_id=user_id, school_id=school_id, action=action,
        entity=entity, entity_id=str(entity_id) if entity_id is not None else None,
        details=details, created_at=datetime.utcnow()
    ))
