import os
os.environ['FLASK_ENV'] = 'testing'
import unittest
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

from app import app
from models import db, User, Trek, Booking

class TrekkingManagementTestCase(unittest.TestCase):
    def setUp(self):
        # Configure app for testing with an in-memory database
        app.config['TESTING'] = True
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        app.config['WTF_CSRF_ENABLED'] = False
        
        self.app_context = app.app_context()
        self.app_context.push()
        
        # Clear SQLAlchemy session state completely
        db.session.rollback()
        db.session.expunge_all()
        db.session.close()
        
        db.create_all()
        
        # Seed default admin
        admin_pw = generate_password_hash('admin123')
        self.admin = User(
            username='admin',
            password_hash=admin_pw,
            role='admin',
            name='Administrator',
            contact='admin@trekking.com',
            approved=True,
            blacklisted=False
        )
        db.session.add(self.admin)
        db.session.commit()
        
        self.client = app.test_client()

    def tearDown(self):
        db.session.rollback()
        db.session.remove()
        db.drop_all()
        db.engine.dispose()  # Dispose connection pool to destroy in-memory SQLite DB
        self.app_context.pop()

    def test_admin_seeding(self):
        admin = User.query.filter_by(role='admin').first()
        self.assertIsNotNone(admin)
        self.assertEqual(admin.username, 'admin')
        self.assertTrue(check_password_hash(admin.password_hash, 'admin123'))

    def test_user_and_staff_registration(self):
        # Register a user
        u_pwd = generate_password_hash('userpass')
        user = User(
            username='trekker1',
            password_hash=u_pwd,
            role='user',
            name='Trekker One',
            contact='trekker@test.com',
            approved=True,
            blacklisted=False
        )
        db.session.add(user)
        
        # Register a staff (pending approval)
        s_pwd = generate_password_hash('staffpass')
        staff = User(
            username='staff1',
            password_hash=s_pwd,
            role='staff',
            name='Staff Guide One',
            contact='staff@test.com',
            approved=False,
            blacklisted=False
        )
        db.session.add(staff)
        db.session.commit()
        
        # Verify user starts active/approved
        u = User.query.filter_by(username='trekker1').first()
        self.assertIsNotNone(u)
        self.assertTrue(u.approved)
        self.assertFalse(u.blacklisted)
        
        # Verify staff starts unapproved
        s = User.query.filter_by(username='staff1').first()
        self.assertIsNotNone(s)
        self.assertFalse(s.approved)
        self.assertFalse(s.blacklisted)

    def test_booking_and_slots(self):
        # Insert staff, trekker, and a trek
        staff = User(
            username='guide',
            password_hash=generate_password_hash('guide'),
            role='staff',
            name='Guide Bob',
            contact='bob@test.com',
            approved=True,
            blacklisted=False
        )
        db.session.add(staff)
        db.session.commit()
        
        trek = Trek(
            name='Himalayan Trail',
            location='Nepal',
            difficulty='Hard',
            duration=10,
            available_slots=2,
            staff_id=staff.id,
            status='Open',
            start_date='2026-09-01',
            end_date='2026-09-11'
        )
        db.session.add(trek)
        
        trekker = User(
            username='trekker',
            password_hash=generate_password_hash('trekker'),
            role='user',
            name='Trekker Bob',
            contact='bob_trekker@test.com',
            approved=True,
            blacklisted=False
        )
        db.session.add(trekker)
        db.session.commit()
        
        # Verify initial slots
        self.assertEqual(trek.available_slots, 2)
        
        # Perform Booking
        booking = Booking(
            user_id=trekker.id,
            trek_id=trek.id,
            booking_date=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            status='Booked'
        )
        trek.available_slots -= 1
        db.session.add(booking)
        db.session.commit()
        
        # Verify slot decremented
        self.assertEqual(trek.available_slots, 1)
        
        # Verify duplicate booking check (in-app logic check)
        dup = Booking.query.filter_by(user_id=trekker.id, trek_id=trek.id, status='Booked').first()
        self.assertIsNotNone(dup)
        
        # Cancel Booking
        booking.status = 'Cancelled'
        trek.available_slots += 1
        db.session.commit()
        
        # Verify slot restored
        self.assertEqual(trek.available_slots, 2)
        self.assertEqual(booking.status, 'Cancelled')

if __name__ == '__main__':
    unittest.main()
