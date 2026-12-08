import os
from pathlib import Path
from flask import Flask, render_template, request
from flask_migrate import Migrate, stamp
from flask_login import LoginManager, current_user
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv
from models import db, User, Complaint, Support, Activity, Note, Notification, Department, Jurisdiction, CatalogState
from constants import CATEGORIES, DEPARTMENTS, STATUSES, URGENCIES, LANGUAGES
from services.urgency import classify_urgency, predict_urgency
from web_helpers import log_action, notify, department_names, jurisdiction_names, seed_departments, role_required, allowed_file

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/'.env')
from config import Config
app=Flask(__name__)
app.config.from_object(Config)
Path(app.config['UPLOAD_FOLDER']).mkdir(parents=True, exist_ok=True)
db.init_app(app); migrate=Migrate(app,db); login=LoginManager(app); login.login_view='login'; csrf=CSRFProtect(app)

@login.user_loader
def load_user(uid): return db.session.get(User,int(uid))

@app.context_processor
def inject():
 unread=Notification.query.filter_by(user_id=current_user.id,read_at=None).count() if current_user.is_authenticated else 0
 return dict(categories=CATEGORIES,departments=department_names(),jurisdictions=jurisdiction_names(),statuses=STATUSES,urgencies=URGENCIES,languages=LANGUAGES,lang=request.cookies.get('language','en'),unread_notifications=unread)
@app.cli.command('init-db')
def init_db():
 db.create_all(); seed_departments(); stamp(directory='migrations'); print('Database tables and starter departments are ready. Add jurisdictions in Admin, then review /admin/setup to create the first administrator.')
if __name__=='__main__':
 import sys
 sys.modules['app']=sys.modules[__name__]
from routes import register_routes
register_routes(app)
if __name__=='__main__':
 with app.app_context(): db.create_all(); seed_departments(); stamp(directory='migrations')
 app.run(host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','5000')),debug=False)
