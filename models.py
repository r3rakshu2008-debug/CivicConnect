"""SQLAlchemy models for CivicConnect."""
from datetime import datetime, timezone
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='citizen', nullable=False)
    department = db.Column(db.String(80))
    jurisdiction = db.Column(db.String(140))
    approved = db.Column(db.Boolean, default=False)
    suspended = db.Column(db.Boolean, default=False)
    created = db.Column(db.DateTime, default=utcnow)


class Complaint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tracking_id = db.Column(db.String(24), unique=True, index=True, nullable=False)
    title = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(60), nullable=False)
    address = db.Column(db.String(220), nullable=False)
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    urgency = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(30), default='Submitted')
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    authority_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    attachment = db.Column(db.String(180))
    created = db.Column(db.DateTime, default=utcnow)
    updated = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    resolved_at = db.Column(db.DateTime)
    public_demo = db.Column(db.Boolean, default=False)
    citizen = db.relationship('User', foreign_keys=[user_id])
    authority = db.relationship('User', foreign_keys=[authority_id])
    supports = db.relationship('Support', cascade='all,delete-orphan')


class Support(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created = db.Column(db.DateTime, default=utcnow)
    __table_args__ = (db.UniqueConstraint('complaint_id', 'user_id'),)


class Activity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'))
    actor_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    kind = db.Column(db.String(40), nullable=False)
    detail = db.Column(db.String(500), nullable=False)
    created = db.Column(db.DateTime, default=utcnow)


class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'), nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created = db.Column(db.DateTime, default=utcnow)


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaint.id'))
    title = db.Column(db.String(120), nullable=False)
    body = db.Column(db.String(500), nullable=False)
    read_at = db.Column(db.DateTime)
    created = db.Column(db.DateTime, default=utcnow, index=True)
    complaint = db.relationship('Complaint')


class Department(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created = db.Column(db.DateTime, default=utcnow)


class Jurisdiction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), unique=True, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created = db.Column(db.DateTime, default=utcnow)


class CatalogState(db.Model):
    key = db.Column(db.String(50), primary_key=True)
    created = db.Column(db.DateTime, default=utcnow)
