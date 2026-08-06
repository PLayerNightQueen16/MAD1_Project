from models import db, User
from werkzeug.security import generate_password_hash

def init_db(app):
    with app.app_context():
        # Create database tables programmatically
        db.create_all()
        
        # Check if default admin exists, if not seed it
        admin_user = User.query.filter_by(role='admin').first()
        if not admin_user:
            hashed_pw = generate_password_hash('admin123')
            admin = User(
                username='admin',
                password_hash=hashed_pw,
                role='admin',
                name='Administrator',
                contact='admin@trekking.com',
                approved=True,
                blacklisted=False
            )
            db.session.add(admin)
            db.session.commit()
            print("Admin user seeded successfully (admin/admin123).")
        else:
            print("Database already contains an admin user.")
