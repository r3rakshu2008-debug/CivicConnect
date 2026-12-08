import unittest
from io import BytesIO
from pathlib import Path
from flask import g
from app import app, db, User, Complaint, Support, Activity, Note, Notification, Department, Jurisdiction, seed_departments, predict_urgency
from werkzeug.security import check_password_hash, generate_password_hash


class CivicConnectFlows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True, WTF_CSRF_ENABLED=False,
                          SQLALCHEMY_DATABASE_URI='sqlite:///:memory:',
                          SECRET_KEY='test-secret')
        cls.ctx = app.app_context()
        cls.ctx.push()
        db.create_all()
        seed_departments()

    @classmethod
    def tearDownClass(cls):
        db.session.remove()
        db.drop_all()
        cls.ctx.pop()

    def setUp(self):
        g.pop('_login_user', None)
        self.uploads_before = set(Path(app.config['UPLOAD_FOLDER']).glob('*'))
        db.session.query(Notification).delete()
        db.session.query(Activity).delete()
        db.session.query(Jurisdiction).delete()
        db.session.query(Support).delete()
        db.session.query(Note).delete()
        db.session.query(Complaint).delete()
        db.session.query(User).delete()
        db.session.commit()
        self.client = app.test_client()

    def tearDown(self):
        for path in set(Path(app.config['UPLOAD_FOLDER']).glob('*')) - self.uploads_before:
            if path.is_file():
                path.unlink()

    def register_citizen(self, email):
        return self.client.post('/register', data={
            'name': 'Demo Citizen', 'email': email, 'password': 'citizen-password-123',
            'role': 'citizen'
        }, follow_redirects=True)

    def login(self, email, password='citizen-password-123'):
        return self.client.post('/login', data={'email': email, 'password': password},
                                follow_redirects=True)

    def test_guest_pages_and_empty_live_metrics(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/explore').status_code, 200)
        self.assertEqual(self.client.get('/api/complaints').json, [])

    def test_language_preference_switches_and_returns_to_current_page(self):
        response = self.client.post('/language', data={'language': 'ta'},
                                    headers={'Referer': 'http://localhost/explore'},
                                    follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<html lang="ta">', response.data)
        self.assertIn(b'data-language="ta"', response.data)

    def test_authority_portal_links_to_application_and_id_upload(self):
        portal = self.client.get('/authority/login')
        self.assertEqual(portal.status_code, 302)
        self.assertIn('/login?role=authority', portal.headers['Location'])
        login = self.client.get('/login?role=authority')
        self.assertIn(b'Authority portal', login.data)
        application = self.client.get('/register?role=authority')
        self.assertEqual(application.status_code, 200)
        self.assertIn(b'name="document"', application.data)
        self.assertIn(b'Government ID / verification document', application.data)
        self.assertIn(b'PDF, PNG or JPG', application.data)

    def test_citizen_report_tracking_and_owner_privacy(self):
        self.register_citizen('first@example.test')
        self.login('first@example.test')
        response = self.client.post('/complaints/new', data={
            'title': 'Sparking electrical cable', 'category': 'Electricity',
            'description': 'A live wire is sparking beside the public walkway.',
            'address': 'Demo Park, Chennai', 'lat': '13.08', 'lng': '80.27'
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Complaint.query.count(), 1, response.data.decode())
        complaint = Complaint.query.one()
        self.assertEqual(complaint.urgency, 'Critical')
        self.assertIn(complaint.tracking_id.encode(), response.data)
        self.assertEqual(self.client.get('/api/complaints').json[0]['lat'], 13.08)
        self.client.post('/logout')
        self.register_citizen('second@example.test')
        self.login('second@example.test')
        self.assertEqual(self.client.get('/track/' + complaint.tracking_id).status_code, 404)

    def test_community_support_is_unique_and_persistent(self):
        owner = User(name='Owner', email='owner@test', password=generate_password_hash('x'), role='citizen', approved=True)
        supporter = User(name='Supporter', email='supporter@test', password=generate_password_hash('y'), role='citizen', approved=True)
        db.session.add_all([owner, supporter]); db.session.flush()
        complaint = Complaint(tracking_id='CC-TEST-001', title='Road damage', description='A damaged road needs repair.', category='Road damage', address='Demo street', urgency='Moderate', user_id=owner.id)
        db.session.add(complaint); db.session.commit()
        self.client.post('/login', data={'email': 'supporter@test', 'password': 'y'})
        first = self.client.post(f'/complaints/{complaint.id}/support')
        self.assertEqual(first.status_code, 302)
        self.assertEqual(Support.query.count(), 1)
        self.assertEqual(Notification.query.filter_by(user_id=owner.id).count(), 1)
        self.client.post(f'/complaints/{complaint.id}/support')
        self.assertEqual(Support.query.count(), 0)

    def test_authority_requires_admin_approval(self):
        authority = User(name='Officer', email='officer@test', password=generate_password_hash('pw'), role='authority', approved=False)
        db.session.add(authority); db.session.commit()
        self.client.post('/login', data={'email': 'officer@test', 'password': 'pw'})
        self.assertEqual(self.client.get('/authority').status_code, 403)

    def test_admin_assignment_and_authority_status_update(self):
        admin = User(name='Admin', email='admin@test', password=generate_password_hash('adminpw'), role='admin', approved=True)
        officer = User(name='Officer', email='officer@test', password=generate_password_hash('officerpw'), role='authority', department='Public Works', approved=True)
        owner = User(name='Owner', email='owner@test', password=generate_password_hash('ownerpw'), role='citizen', approved=True)
        db.session.add_all([admin, officer, owner]); db.session.flush()
        complaint = Complaint(tracking_id='CC-TEST-002', title='Damaged road', description='A road surface is damaged.', category='Road damage', address='Demo road', urgency='Moderate', user_id=owner.id)
        db.session.add(complaint); db.session.commit()
        self.client.post('/login', data={'email': 'admin@test', 'password': 'adminpw'})
        self.assertEqual(self.client.get('/admin').status_code, 200)
        self.client.post(f'/complaints/{complaint.id}/assign', data={'authority_id': officer.id})
        self.assertEqual(Complaint.query.one().status, 'Assigned')
        self.assertEqual(Notification.query.filter_by(user_id=officer.id).count(), 1)
        self.assertEqual(Notification.query.filter_by(user_id=owner.id).count(), 1)
        self.client.post('/logout')
        self.client.post('/login', data={'email': 'officer@test', 'password': 'officerpw'})
        self.assertEqual(self.client.get('/authority').status_code, 200)
        self.client.post(f'/complaints/{complaint.id}/update', data={'status': 'In progress', 'message': 'Work is scheduled.'})
        self.assertEqual(Complaint.query.one().status, 'In progress')
        self.assertEqual(Notification.query.filter_by(user_id=owner.id).count(), 2)
        self.assertGreater(Activity.query.filter_by(complaint_id=complaint.id).count(), 0)
        self.client.post('/logout'); self.client.post('/login',data={'email':'admin@test','password':'adminpw'})
        self.client.post(f'/complaints/{complaint.id}/update',data={'status':'In progress','urgency':'High','reason':'short'})
        self.assertEqual(Complaint.query.one().urgency,'Moderate')
        self.client.post(f'/complaints/{complaint.id}/update',data={'status':'In progress','urgency':'High','reason':'Verified hazard details'})
        self.assertEqual(Complaint.query.one().urgency,'High')
        self.assertTrue(Activity.query.filter_by(complaint_id=complaint.id,kind='urgency_override').first())

    def test_demonstration_classifier_flags_safety_signal(self):
        self.assertEqual(predict_urgency('Live wire', 'Sparking cable beside homes', 'Electricity'), 'Critical')

    def test_account_profile_update_requires_valid_credentials_for_password_change(self):
        citizen = User(name='Citizen', email='citizen@test', password=generate_password_hash('old-password-123'), role='citizen', approved=True)
        db.session.add(citizen); db.session.commit()
        self.client.post('/login', data={'email': 'citizen@test', 'password': 'old-password-123'})
        denied = self.client.post('/account', data={'name': 'Updated', 'email': 'citizen@test', 'new_password': 'new-password-123', 'current_password': 'wrong-password'})
        self.assertEqual(denied.status_code, 200)
        self.assertTrue(check_password_hash(db.session.get(User, citizen.id).password, 'old-password-123'))
        self.client.post('/account', data={'name': 'Updated Citizen', 'email': 'citizen@test', 'new_password': '', 'current_password': ''})
        self.assertEqual(db.session.get(User, citizen.id).name, 'Updated Citizen')

    def test_authority_application_review_and_private_document(self):
        db.session.add(Jurisdiction(name='Demo Ward')); db.session.commit()
        self.client.post('/register', data={
            'name': 'Applicant', 'email': 'applicant@test', 'password': 'authority-password-123',
            'role': 'authority', 'department': 'Public Works', 'jurisdiction': 'Demo Ward',
            'document': (BytesIO(b'%PDF-1.4 demo'), 'verification.pdf')
        }, content_type='multipart/form-data', follow_redirects=True)
        applicant = User.query.filter_by(email='applicant@test').one()
        self.assertFalse(applicant.approved)
        self.client.post('/login', data={'email': 'applicant@test', 'password': 'authority-password-123'})
        self.assertEqual(self.client.get('/authority').status_code, 403)
        self.client.post('/logout')
        admin = User(name='Admin', email='admin@test', password=generate_password_hash('adminpw'), role='admin', approved=True)
        db.session.add(admin); db.session.commit()
        self.client.post('/login', data={'email': 'admin@test', 'password': 'adminpw'})
        self.assertEqual(self.client.get('/admin').status_code, 200)
        document = self.client.get(f'/admin/authority/{applicant.id}/document')
        self.assertEqual(document.status_code, 200)
        self.assertIn(b'%PDF', document.data)
        document.close()
        self.client.post(f'/admin/authority/{applicant.id}', data={'action': 'approve'})
        self.assertTrue(db.session.get(User, applicant.id).approved)

    def test_in_app_notification_is_private_and_can_be_read(self):
        citizen=User(name='Citizen',email='notify@test',password=generate_password_hash('pw'),role='citizen',approved=True)
        other=User(name='Other',email='other@test',password=generate_password_hash('pw'),role='citizen',approved=True)
        db.session.add_all([citizen,other]); db.session.flush()
        complaint=Complaint(tracking_id='CC-NOTIFY-01',title='Damaged road',description='Road damage needs attention.',category='Road damage',address='Demo',urgency='Low',user_id=citizen.id)
        db.session.add(complaint); db.session.flush()
        notification=Notification(user_id=citizen.id,complaint_id=complaint.id,title='Status update',body='Your report is assigned.')
        db.session.add(notification); db.session.commit()
        self.client.post('/login',data={'email':'other@test','password':'pw'})
        self.assertEqual(self.client.post(f'/notifications/{notification.id}/read').status_code,404)
        self.client.post('/logout'); self.client.post('/login',data={'email':'notify@test','password':'pw'})
        response=self.client.get('/notifications')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'1 unread',response.data)
        self.client.post(f'/notifications/{notification.id}/read')
        self.assertIsNotNone(db.session.get(Notification,notification.id).read_at)

    def test_admin_can_manage_service_areas(self):
        admin=User(name='Admin',email='catalog@test',password=generate_password_hash('pw'),role='admin',approved=True)
        db.session.add(admin); db.session.commit()
        self.client.post('/login',data={'email':'catalog@test','password':'pw'})
        self.assertEqual(self.client.get('/admin/catalog').status_code,200)
        self.client.post('/admin/catalog/jurisdiction',data={'action':'add','name':'North Ward'})
        self.assertIsNotNone(Jurisdiction.query.filter_by(name='North Ward').first())
        self.client.post('/admin/catalog/jurisdiction',data={'action':'remove','name':'North Ward'})
        self.assertIsNone(Jurisdiction.query.filter_by(name='North Ward').first())
        self.client.post('/admin/catalog/department',data={'action':'add','name':'Parks and Trees'})
        self.assertIsNotNone(Department.query.filter_by(name='Parks and Trees').first())
        self.client.post('/admin/catalog/department',data={'action':'remove','name':'Parks and Trees'})
        self.assertIsNone(Department.query.filter_by(name='Parks and Trees').first())


if __name__ == '__main__':
    unittest.main()
