"""Shared authorization, audit, notification and catalog helpers."""
from functools import wraps
from flask import abort, render_template
from flask_login import current_user, login_required
from models import db, Activity, Notification, Department, Jurisdiction, CatalogState


def log_action(kind, detail, complaint_id=None):
    db.session.add(Activity(complaint_id=complaint_id,
                            actor_id=current_user.id if current_user.is_authenticated else None,
                            kind=kind, detail=detail[:500]))


def notify(user_id, title, body, complaint_id=None):
    if user_id:
        db.session.add(Notification(user_id=user_id, title=title[:120], body=body[:500], complaint_id=complaint_id))


def department_names():
    return [d.name for d in Department.query.filter_by(active=True).order_by(Department.name).all()]


def jurisdiction_names():
    return [j.name for j in Jurisdiction.query.filter_by(active=True).order_by(Jurisdiction.name).all()]


def seed_departments():
    if not db.session.get(CatalogState, 'departments_seeded'):
        if not Department.query.first():
            from constants import DEPARTMENTS
            db.session.add_all([Department(name=name) for name in DEPARTMENTS])
        db.session.add(CatalogState(key='departments_seeded'))
        db.session.commit()


def role_required(*roles, verified=False):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.suspended:
                abort(403)
            if current_user.role not in roles:
                abort(403)
            if verified and not current_user.approved:
                return render_template('pending.html'), 403
            return fn(*args, **kwargs)
        return wrapped
    return deco


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'jpg','jpeg','png','webp','mp4','pdf'}
