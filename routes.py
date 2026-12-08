"""Flask page and API routes for CivicConnect."""
import os
import re
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from flask import render_template, request, redirect, url_for, flash, abort, jsonify, send_from_directory
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from models import db, User, Complaint, Support, Activity, Note, Notification, Department, Jurisdiction
from constants import CATEGORIES, LANGUAGES, STATUSES, URGENCIES
from services.urgency import classify_urgency
from web_helpers import log_action, notify, department_names, jurisdiction_names, role_required, allowed_file


def register_routes(app):
    @app.get('/')
    def home():
     count=Complaint.query.count(); resolved=Complaint.query.filter(Complaint.status.in_(['Resolved','Closed'])).count(); open_count=Complaint.query.filter(~Complaint.status.in_(['Resolved','Closed'])).count()
     public=Complaint.query.filter(Complaint.lat.isnot(None),Complaint.lng.isnot(None)).order_by(Complaint.created.desc()).limit(150).all()
     return render_template('home.html',count=count,resolved=resolved,open_count=open_count,complaints=public)
    @app.route('/register',methods=['GET','POST'])
    def register():
     if request.method=='POST':
      name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('password',''); role=request.form.get('role','citizen')
      if len(name)<2 or len(password)<10 or '@' not in email or role not in ('citizen','authority') or (role=='authority' and (request.form.get('department') not in department_names() or request.form.get('jurisdiction') not in jurisdiction_names())): flash('Enter valid account details. Authority applications need an active department and jurisdiction.','error')
      elif User.query.filter_by(email=email).first(): flash('An account already uses that email.','error')
      else:
       u=User(name=name,email=email,password=generate_password_hash(password),role=role,department=request.form.get('department') if role=='authority' else None,jurisdiction=request.form.get('jurisdiction') if role=='authority' else None,approved=False if role=='authority' else True)
       db.session.add(u); db.session.flush()
       if role=='authority':
        f=request.files.get('document')
        if not f or not f.filename or f.filename.rsplit('.',1)[-1].lower() not in {'pdf','png','jpg','jpeg'}: db.session.rollback(); flash('Authority applications need a PDF, PNG or JPG verification document.','error'); return redirect(url_for('register'))
        namepart=secure_filename(f.filename); stored=f'{u.id}_{uuid.uuid4().hex}_{namepart}'; f.save(Path(app.config['UPLOAD_FOLDER'])/stored); db.session.add(Activity(actor_id=u.id,kind='authority_application',detail=f'Verification document submitted: {stored}'))
       db.session.commit(); flash('Account created. Authority access begins after admin verification.' if role=='authority' else 'Account created. Sign in to continue.','success'); return redirect(url_for('login'))
     return render_template('register.html')
    @app.route('/login',methods=['GET','POST'])
    def login():
     if request.method=='POST':
      u=User.query.filter_by(email=request.form.get('email','').strip().lower()).first()
      if not u or not check_password_hash(u.password,request.form.get('password','')) or u.suspended: flash('Email or password was not accepted.','error')
      else:
       login_user(u); return redirect(url_for('admin_dashboard' if u.role=='admin' else 'authority_dashboard' if u.role=='authority' else 'dashboard'))
     return render_template('login.html')
    @app.get('/authority/login')
    def authority_login_entry():
     return redirect(url_for('login', role='authority'))
    @app.post('/logout')
    @login_required
    def logout(): logout_user(); flash('You have signed out.','success'); return redirect(url_for('home'))
    @app.route('/account',methods=['GET','POST'])
    @login_required
    def account():
     if current_user.suspended: abort(403)
     if request.method=='POST':
      name=request.form.get('name','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('new_password','')
      duplicate=User.query.filter(User.email==email,User.id!=current_user.id).first()
      if len(name)<2 or '@' not in email or duplicate: flash('Enter a valid name and unused email address.','error')
      elif password and (len(password)<10 or not check_password_hash(current_user.password,request.form.get('current_password',''))): flash('A new password needs 10 characters and a correct current password.','error')
      else:
       current_user.name=name[:100]; current_user.email=email
       if password: current_user.password=generate_password_hash(password)
       log_action('account_updated','Account profile or password changed.'); db.session.commit(); flash('Account settings saved.','success'); return redirect(url_for('account'))
     return render_template('account.html')
    @app.post('/language')
    def language():
     code=request.form.get('language','en'); resp=redirect(request.referrer or url_for('home'))
     if code in LANGUAGES: resp.set_cookie('language',code,max_age=31536000,samesite='Lax')
     return resp
    @app.get('/dashboard')
    @role_required('citizen')
    def dashboard():
     rows=Complaint.query.filter_by(user_id=current_user.id).order_by(Complaint.created.desc()).all(); notes=Activity.query.join(Complaint).filter(Complaint.user_id==current_user.id).order_by(Activity.created.desc()).limit(15).all()
     return render_template('dashboard.html',rows=rows,activities=notes,support_count=sum(len(c.supports) for c in rows))
    @app.get('/notifications')
    @login_required
    def notifications():
     if current_user.suspended: abort(403)
     rows=Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created.desc()).limit(100).all()
     return render_template('notifications.html',rows=rows)
    @app.post('/notifications/read-all')
    @login_required
    def mark_all_notifications_read():
     if current_user.suspended: abort(403)
     Notification.query.filter_by(user_id=current_user.id,read_at=None).update({'read_at':datetime.now(timezone.utc)},synchronize_session=False); db.session.commit()
     flash('Notifications marked as read.','success'); return redirect(url_for('notifications'))
    @app.post('/notifications/<int:nid>/read')
    @login_required
    def mark_notification_read(nid):
     if current_user.suspended: abort(403)
     n=Notification.query.filter_by(id=nid,user_id=current_user.id).first_or_404()
     if n.read_at is None: n.read_at=datetime.now(timezone.utc); db.session.commit()
     return redirect(url_for('track',tracking_id=n.complaint.tracking_id) if n.complaint_id else url_for('notifications'))
    @app.route('/complaints/new',methods=['GET','POST'])
    @role_required('citizen')
    def new_complaint():
     if request.method=='POST':
      title=request.form.get('title','').strip(); desc=request.form.get('description','').strip(); cat=request.form.get('category',''); address=request.form.get('address','').strip()
      try: lat=float(request.form.get('lat') or ''); lng=float(request.form.get('lng') or '')
      except ValueError: lat=lng=None
      if not title or len(title)>140 or len(desc)<20 or cat not in CATEGORIES or len(address)<3 or (lat is not None and not -90<=lat<=90) or (lng is not None and not -180<=lng<=180) or ((lat is None)!=(lng is None)): flash('Check the title, 20-character description, category and location. Provide both coordinates or leave both blank.','error')
      else:
       f=request.files.get('attachment'); filename=None
       if f and f.filename:
        if not allowed_file(f.filename): flash('Use a JPG, PNG, WEBP, MP4 or PDF file under 8 MB.','error'); return render_template('new.html')
        filename=f'{uuid.uuid4().hex}_{secure_filename(f.filename)}'; f.save(Path(app.config['UPLOAD_FOLDER'])/filename)
       ai=classify_urgency(title,desc,cat,address)
       c=Complaint(tracking_id='CC-'+datetime.now(timezone.utc).strftime('%y%m%d')+'-'+secrets.token_hex(3).upper(),title=title,description=desc,category=cat,address=address,lat=lat,lng=lng,urgency=ai['label'],user_id=current_user.id,attachment=filename)
       db.session.add(c); db.session.flush(); log_action('submitted',f"Demonstration model {ai['model_version']} suggested {c.urgency} ({ai['confidence']:.0%} uncalibrated score); safety signal={ai['safety_signal']}.",c.id); db.session.commit(); flash(f'Complaint submitted. Tracking ID: {c.tracking_id}','success'); return redirect(url_for('dashboard'))
     return render_template('new.html')
    def allowed_file(filename): return '.' in filename and filename.rsplit('.',1)[1].lower() in {'jpg','jpeg','png','webp','mp4','pdf'}
    @app.get('/track/<tracking_id>')
    @login_required
    def track(tracking_id):
     if current_user.suspended: abort(403)
     c=Complaint.query.filter_by(tracking_id=tracking_id).first_or_404()
     if current_user.role=='citizen' and c.user_id!=current_user.id: abort(404)
     if current_user.role=='authority' and (not current_user.approved or c.authority_id!=current_user.id): abort(404)
     activity=Activity.query.filter_by(complaint_id=c.id).order_by(Activity.created.asc()).all(); notes=Note.query.filter_by(complaint_id=c.id).order_by(Note.created.desc()).all() if current_user.role in ('admin','authority') else []
     return render_template('track.html',c=c,activity=activity,notes=notes)
    @app.post('/complaints/<int:cid>/support')
    @role_required('citizen')
    def support(cid):
     c=Complaint.query.get_or_404(cid)
     if c.user_id==current_user.id: flash('You cannot support your own report.','error')
     elif Support.query.filter_by(complaint_id=cid,user_id=current_user.id).first(): db.session.delete(Support.query.filter_by(complaint_id=cid,user_id=current_user.id).first()); db.session.commit(); flash('Your support was removed.','success')
     else: db.session.add(Support(complaint_id=cid,user_id=current_user.id)); notify(c.user_id,'A neighbor supported your report',f'Your report “{c.title}” received community support.',c.id); db.session.commit(); flash('Your support was added.','success')
     return redirect(request.referrer or url_for('explore'))
    @app.get('/explore')
    def explore():
     rows=Complaint.query.filter(Complaint.lat.isnot(None),Complaint.lng.isnot(None)).order_by(Complaint.created.desc()).limit(300).all(); return render_template('explore.html',complaints=rows)
    @app.get('/api/complaints')
    def complaint_api():
     rows=Complaint.query.filter(Complaint.lat.isnot(None),Complaint.lng.isnot(None)).order_by(Complaint.created.desc()).limit(500).all()
     return jsonify([{'id':c.id,'title':c.title,'category':c.category,'status':c.status,'urgency':c.urgency,'lat':c.lat,'lng':c.lng,'supports':len(c.supports),'tracking_id':c.tracking_id,'created':c.created.isoformat()} for c in rows])
    @app.get('/api/similar')
    @login_required
    def similar_api():
     if current_user.suspended: abort(403)
     text=(request.args.get('q','')+' '+request.args.get('description','')+' '+request.args.get('category','')).lower(); words=set(re.findall(r'[a-z]{3,}',text)); out=[]
     for c in Complaint.query.filter(Complaint.status.notin_(['Resolved','Closed'])).order_by(Complaint.created.desc()).limit(500):
      if current_user.role=='citizen' and c.user_id==current_user.id: continue
      other=set(re.findall(r'[a-z]{3,}',(c.title+' '+c.description+' '+c.category).lower())); score=len(words&other)/max(1,len(words|other))
      if score>=.12: out.append({'tracking_id':c.tracking_id,'title':c.title,'category':c.category,'status':c.status,'supports':len(c.supports),'similarity':round(score,2)})
     return jsonify(sorted(out,key=lambda x:x['similarity'],reverse=True)[:5])
    @app.get('/authority')
    @role_required('authority',verified=True)
    def authority_dashboard():
     rows=Complaint.query.filter_by(authority_id=current_user.id).order_by(Complaint.created.desc()).all(); return render_template('authority.html',rows=rows)
    @app.post('/complaints/<int:cid>/assign')
    @role_required('admin')
    def assign(cid):
     c=Complaint.query.get_or_404(cid); aid=request.form.get('authority_id',type=int); a=db.session.get(User,aid) if aid else None
     if a and a.role=='authority' and a.approved and not a.suspended: c.authority_id=a.id; c.status='Assigned'; log_action('assigned',f'Assigned to {a.department} authority.',c.id); notify(a.id,'A report was assigned to your department',f'{c.tracking_id}: {c.title}',c.id); notify(c.user_id,'Your report was assigned',f'{c.tracking_id} is now assigned to {a.department}.',c.id); db.session.commit(); flash('Complaint assigned.','success')
     else: flash('Select a verified authority.','error')
     return redirect(request.referrer or url_for('admin_dashboard'))
    @app.post('/complaints/<int:cid>/update')
    @role_required('authority','admin',verified=True)
    def update_complaint(cid):
     c=Complaint.query.get_or_404(cid)
     if current_user.role=='authority' and c.authority_id!=current_user.id: abort(403)
     status=request.form.get('status'); msg=request.form.get('message','').strip(); urgency=request.form.get('urgency'); reason=request.form.get('reason','').strip()
     if current_user.role=='admin' and urgency in URGENCIES and urgency!=c.urgency and len(reason)<8:
      flash('Add an override reason of at least 8 characters.','error'); return redirect(url_for('track',tracking_id=c.tracking_id))
     if status not in STATUSES: flash('Choose a valid status.','error')
     else:
      old=c.status; c.status=status
      if status in ('Resolved','Closed'): c.resolved_at=datetime.now(timezone.utc)
      log_action('status',f'{old} → {status}. {msg}'.strip(),c.id)
      notify(c.user_id,'Your report status changed',f'{c.tracking_id}: {old} → {status}.'+(f' {msg}' if msg else ''),c.id)
      if current_user.role=='admin' and urgency in URGENCIES and urgency!=c.urgency and len(reason)>=8:
       log_action('urgency_override',f'{c.urgency} → {urgency}: {reason}',c.id); c.urgency=urgency
      if current_user.role in ('admin','authority') and request.form.get('note','').strip(): db.session.add(Note(complaint_id=c.id,author_id=current_user.id,body=request.form['note'].strip()[:2000]))
      db.session.commit(); flash('Complaint activity saved.','success')
     return redirect(url_for('track',tracking_id=c.tracking_id))
    @app.get('/admin/setup')
    def admin_setup():
     if not os.getenv('ADMIN_SETUP_KEY'): abort(503)
     if User.query.filter_by(role='admin').first(): abort(404)
     return render_template('admin_setup.html')
    @app.post('/admin/setup')
    def admin_setup_post():
     if not os.getenv('ADMIN_SETUP_KEY'): abort(503)
     if User.query.filter_by(role='admin').first(): abort(404)
     if request.form.get('setup_key')!=os.getenv('ADMIN_SETUP_KEY',''): abort(403)
     email=request.form.get('email','').strip().lower(); password=request.form.get('password','')
     if len(password)<14 or not email or User.query.filter_by(email=email).first(): flash('Use a new email and password with at least 14 characters.','error'); return redirect(url_for('admin_setup'))
     u=User(name=request.form.get('name','Administrator')[:100],email=email,password=generate_password_hash(password),role='admin',approved=True); db.session.add(u); db.session.commit(); flash('Admin account created. Sign in.','success'); return redirect(url_for('login'))
    @app.get('/admin')
    @role_required('admin')
    def admin_dashboard():
     complaints=Complaint.query.order_by(Complaint.created.desc()).all(); authorities=User.query.filter_by(role='authority').order_by(User.created.desc()).all(); users=User.query.order_by(User.created.desc()).limit(300).all(); activities=Activity.query.order_by(Activity.created.desc()).limit(100).all()
     stats={'total':len(complaints),'pending':sum(c.status not in ('Resolved','Closed') for c in complaints),'resolved':sum(c.status in ('Resolved','Closed') for c in complaints),'demo':sum(c.public_demo for c in complaints)}
     categories={name:sum(c.category==name for c in complaints) for name in CATEGORIES}
     urgency={name:sum(c.urgency==name for c in complaints) for name in URGENCIES}
     months=sorted({c.created.strftime('%Y-%m') for c in complaints})[-12:]
     monthly={month:sum(c.created.strftime('%Y-%m')==month for c in complaints) for month in months}
     dept_names=sorted({c.authority.department for c in complaints if c.authority})
     dept_perf={name:{'total':sum(c.authority is not None and c.authority.department==name for c in complaints),'resolved':sum(c.authority is not None and c.authority.department==name and c.status in ('Resolved','Closed') for c in complaints)} for name in dept_names}
     chart_data={'categories':categories,'urgency':urgency,'months':monthly,'departments':dept_perf}
     return render_template('admin.html',rows=complaints,authorities=authorities,users=users,activities=activities,stats=stats,chart_data=chart_data)
    @app.get('/admin/catalog')
    @role_required('admin')
    def admin_catalog():
     return render_template('catalog.html',department_rows=Department.query.order_by(Department.name).all(),jurisdiction_rows=Jurisdiction.query.order_by(Jurisdiction.name).all())
    @app.post('/admin/authority/<int:uid>')
    @role_required('admin')
    def authority_review(uid):
     u=User.query.get_or_404(uid)
     if u.role!='authority': abort(400)
     action=request.form.get('action')
     if action=='approve': u.approved=True; log_action('authority_approved',f'Authority {u.email} approved.'); notify(u.id,'Authority application approved','Your authority account is approved. Sign in to access the department workspace.')
     elif action=='reject': u.approved=False; log_action('authority_rejected',f'Authority {u.email} rejected.'); notify(u.id,'Authority application not approved','Your application was not approved. Contact the platform administrator for details.')
     db.session.commit(); flash('Authority application updated.','success'); return redirect(url_for('admin_dashboard'))
    @app.get('/admin/authority/<int:uid>/document')
    @role_required('admin')
    def authority_document(uid):
     u=User.query.get_or_404(uid)
     if u.role!='authority': abort(404)
     item=Activity.query.filter_by(actor_id=uid,kind='authority_application').order_by(Activity.created.desc()).first()
     if not item: abort(404)
     filename=item.detail.split(': ',1)[-1]
     if not (Path(app.config['UPLOAD_FOLDER'])/filename).is_file(): abort(404)
     return send_from_directory(app.config['UPLOAD_FOLDER'],filename,as_attachment=True)
    @app.post('/admin/user/<int:uid>')
    @role_required('admin')
    def user_manage(uid):
     u=User.query.get_or_404(uid)
     if u.id==current_user.id or u.role=='admin': abort(403)
     u.suspended=not u.suspended; log_action('user_access',f'Account {u.email} suspended={u.suspended}.'); db.session.commit(); flash('Account access updated.','success'); return redirect(url_for('admin_dashboard'))
    @app.post('/admin/catalog/<kind>')
    @role_required('admin')
    def manage_catalog(kind):
     model={'department':Department,'jurisdiction':Jurisdiction}.get(kind)
     if not model: abort(404)
     name=request.form.get('name','').strip(); action=request.form.get('action')
     if action=='add':
      if len(name)<2 or len(name)>140: flash('Enter a name between 2 and 140 characters.','error')
      elif model.query.filter(db.func.lower(model.name)==name.lower()).first(): flash('That entry already exists.','error')
      else: db.session.add(model(name=name)); log_action('catalog_added',f'Added {kind}: {name}.'); db.session.commit(); flash(f'{kind.title()} added.','success')
     elif action=='remove':
      item=model.query.filter_by(name=name).first()
      if not item: flash('Catalog entry was not found.','error')
      elif (kind=='department' and User.query.filter_by(department=name).first()) or (kind=='jurisdiction' and User.query.filter_by(jurisdiction=name).first()): flash('This entry is used by an authority account and cannot be removed.','error')
      else: db.session.delete(item); log_action('catalog_removed',f'Removed {kind}: {name}.'); db.session.commit(); flash(f'{kind.title()} removed.','success')
     return redirect(url_for('admin_catalog'))
    @app.get('/files/<path:filename>')
    @login_required
    def private_file(filename):
     if current_user.suspended: abort(403)
     # Files are private; authority documents are visible only to admins or their applicant.
     safe=secure_filename(filename.split('_',1)[-1]); stored=Path(app.config['UPLOAD_FOLDER'])/filename
     if not stored.is_file(): abort(404)
     if current_user.role=='admin': return send_from_directory(app.config['UPLOAD_FOLDER'],filename,as_attachment=True)
     if current_user.role=='authority' and filename.startswith(str(current_user.id)+'_'): return send_from_directory(app.config['UPLOAD_FOLDER'],filename,as_attachment=True)
     if current_user.role=='citizen':
      c=Complaint.query.filter_by(attachment=filename,user_id=current_user.id).first()
      if c: return send_from_directory(app.config['UPLOAD_FOLDER'],filename,as_attachment=True)
     abort(404)
    @app.errorhandler(403)
    def forbidden(_): return render_template('error.html',code=403,message='This account does not have access to that page.'),403
    @app.errorhandler(404)
    def missing(_): return render_template('error.html',code=404,message='That page or record is unavailable.'),404
