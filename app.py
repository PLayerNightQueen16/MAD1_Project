import os
from flask import Flask, render_template, redirect, url_for, request, flash
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

from models import db, User, Trek, Booking
from database import init_db

app = Flask(__name__)
app.config['SECRET_KEY'] = 'trekking_app_secret_key_123_456'

# Set SQLite path dynamically based on environment
if os.environ.get('FLASK_ENV') == 'testing':
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    app.config['TESTING'] = True
else:
    instance_path = os.path.join(app.root_path, 'instance')
    os.makedirs(instance_path, exist_ok=True)
    app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(instance_path, 'trekking.db')}"

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Bind database and run creation/seeding
db.init_app(app)
if os.environ.get('FLASK_ENV') != 'testing':
    init_db(app)

# Login manager configuration
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Root Redirect Route ---
@app.route('/')
def index():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))
    if current_user.blacklisted:
        logout_user()
        flash("Your account has been blacklisted.", "danger")
        return redirect(url_for('login'))
    
    if current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif current_user.role == 'staff':
        if not current_user.approved:
            logout_user()
            flash("Your staff account is pending administrator approval.", "warning")
            return redirect(url_for('login'))
        return redirect(url_for('staff_dashboard'))
    elif current_user.role == 'user':
        return redirect(url_for('user_dashboard'))
    
    logout_user()
    return redirect(url_for('login'))

# --- Authentication routes ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            if user.blacklisted:
                flash("Your account has been blacklisted by an administrator.", "danger")
                return redirect(url_for('login'))
            
            if user.role == 'staff' and not user.approved:
                flash("Your staff registration is pending approval.", "warning")
                return redirect(url_for('login'))
                
            login_user(user)
            flash(f"Welcome back, {user.name}!", "success")
            return redirect(url_for('index'))
        else:
            flash("Invalid username or password.", "danger")
            
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        name = request.form.get('name', '').strip()
        contact = request.form.get('contact', '').strip()
        role = request.form.get('role', 'user')
        
        if not username or not password or not name or not contact:
            flash("Please fill in all registration fields.", "danger")
            return redirect(url_for('register'))
            
        if role not in ['user', 'staff']:
            role = 'user'
            
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            flash("Username already exists. Please choose a different one.", "danger")
            return redirect(url_for('register'))
            
        hashed_pw = generate_password_hash(password)
        # staff starts as unapproved (approved=False), user starts as approved (approved=True)
        is_approved = True if role == 'user' else False
        
        new_user = User(
            username=username,
            password_hash=hashed_pw,
            role=role,
            name=name,
            contact=contact,
            approved=is_approved,
            blacklisted=False
        )
        db.session.add(new_user)
        db.session.commit()
        
        if role == 'staff':
            flash("Staff registration submitted! Pending administrator approval.", "success")
        else:
            flash("Registration successful! You can now log in.", "success")
            
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for('login'))

# --- Admin Routes ---
@app.route('/admin/dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    total_treks = Trek.query.count()
    total_users = User.query.filter_by(role='user').count()
    total_staff = User.query.filter_by(role='staff').count()
    total_bookings = Booking.query.count()
    
    return render_template('admin_dashboard.html',
                           total_treks=total_treks,
                           total_users=total_users,
                           total_staff=total_staff,
                           total_bookings=total_bookings)

@app.route('/admin/treks')
@login_required
def admin_treks():
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    treks = Trek.query.all()
    return render_template('admin_treks.html', treks=treks)

@app.route('/admin/treks/create', methods=['GET', 'POST'])
@login_required
def create_trek():
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        location = request.form.get('location', '').strip()
        difficulty = request.form.get('difficulty', 'Easy')
        duration = request.form.get('duration', '1')
        available_slots = request.form.get('available_slots', '1')
        start_date = request.form.get('start_date', '')
        end_date = request.form.get('end_date', '')
        staff_id_val = request.form.get('staff_id', '')
        status = request.form.get('status', 'Open')
        
        staff_id = int(staff_id_val) if staff_id_val else None
        
        new_trek = Trek(
            name=name,
            location=location,
            difficulty=difficulty,
            duration=int(duration),
            available_slots=int(available_slots),
            staff_id=staff_id,
            status=status,
            start_date=start_date,
            end_date=end_date
        )
        db.session.add(new_trek)
        db.session.commit()
        flash("Trek created successfully!", "success")
        return redirect(url_for('admin_treks'))
        
    approved_staff = User.query.filter_by(role='staff', approved=True, blacklisted=False).all()
    return render_template('create_trek.html', approved_staff=approved_staff)

@app.route('/admin/treks/edit/<int:trek_id>', methods=['GET', 'POST'])
@login_required
def edit_trek(trek_id):
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    trek = Trek.query.get_or_404(trek_id)
    
    if request.method == 'POST':
        trek.name = request.form.get('name', '').strip()
        trek.location = request.form.get('location', '').strip()
        trek.difficulty = request.form.get('difficulty', 'Easy')
        trek.duration = int(request.form.get('duration', '1'))
        trek.available_slots = int(request.form.get('available_slots', '1'))
        trek.start_date = request.form.get('start_date', '')
        trek.end_date = request.form.get('end_date', '')
        
        staff_id_val = request.form.get('staff_id', '')
        trek.staff_id = int(staff_id_val) if staff_id_val else None
        trek.status = request.form.get('status', 'Open')
        
        db.session.commit()
        flash("Trek updated successfully.", "success")
        return redirect(url_for('admin_treks'))
        
    approved_staff = User.query.filter_by(role='staff', approved=True, blacklisted=False).all()
    return render_template('edit_trek.html', trek=trek, approved_staff=approved_staff)

@app.route('/admin/treks/delete/<int:trek_id>', methods=['POST'])
@login_required
def delete_trek(trek_id):
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    trek = Trek.query.get_or_404(trek_id)
    db.session.delete(trek)
    db.session.commit()
    flash("Trek deleted successfully.", "success")
    return redirect(url_for('admin_treks'))

@app.route('/admin/staff')
@login_required
def admin_staff():
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    staff_list = User.query.filter_by(role='staff').all()
    return render_template('admin_staff.html', staff_list=staff_list)

@app.route('/admin/staff/approve/<int:staff_id>', methods=['POST'])
@login_required
def approve_staff(staff_id):
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    staff = User.query.filter_by(id=staff_id, role='staff').first_or_404()
    staff.approved = True
    db.session.commit()
    flash(f"Staff member {staff.name} is now approved.", "success")
    return redirect(url_for('admin_staff'))

@app.route('/admin/staff/toggle-blacklist/<int:staff_id>', methods=['POST'])
@login_required
def toggle_blacklist_staff(staff_id):
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    staff = User.query.filter_by(id=staff_id, role='staff').first_or_404()
    staff.blacklisted = not staff.blacklisted
    db.session.commit()
    status_str = "blacklisted" if staff.blacklisted else "re-activated"
    flash(f"Staff member {staff.name} has been {status_str}.", "info")
    return redirect(url_for('admin_staff'))

@app.route('/admin/users')
@login_required
def admin_users():
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    users_list = User.query.filter_by(role='user').all()
    return render_template('admin_users.html', users_list=users_list)

@app.route('/admin/users/toggle-blacklist/<int:user_id>', methods=['POST'])
@login_required
def toggle_blacklist_user(user_id):
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    user = User.query.filter_by(id=user_id, role='user').first_or_404()
    user.blacklisted = not user.blacklisted
    db.session.commit()
    status_str = "blacklisted" if user.blacklisted else "re-activated"
    flash(f"Trekker {user.name} has been {status_str}.", "info")
    return redirect(url_for('admin_users'))

@app.route('/admin/bookings')
@login_required
def admin_bookings():
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    bookings = Booking.query.order_by(Booking.id.desc()).all()
    return render_template('admin_bookings.html', bookings=bookings)

@app.route('/admin/search')
@login_required
def admin_search():
    if current_user.role != 'admin':
        flash("Access denied: Admin role required.", "danger")
        return redirect(url_for('index'))
        
    query = request.args.get('q', '').strip()
    matching_treks = []
    matching_staff = []
    matching_users = []
    
    if query:
        # Search Treks
        trek_query = Trek.query.filter((Trek.name.like(f"%{query}%")) | (Trek.location.like(f"%{query}%")))
        if query.isdigit():
            trek_query = Trek.query.filter((Trek.id == int(query)) | (Trek.name.like(f"%{query}%")) | (Trek.location.like(f"%{query}%")))
        matching_treks = trek_query.all()
        
        # Search Staff
        staff_query = User.query.filter_by(role='staff').filter((User.name.like(f"%{query}%")) | (User.username.like(f"%{query}%")))
        if query.isdigit():
            staff_query = User.query.filter_by(role='staff').filter((User.id == int(query)) | (User.name.like(f"%{query}%")) | (User.username.like(f"%{query}%")))
        matching_staff = staff_query.all()
        
        # Search Users
        user_query = User.query.filter_by(role='user').filter((User.name.like(f"%{query}%")) | (User.username.like(f"%{query}%")))
        if query.isdigit():
            user_query = User.query.filter_by(role='user').filter((User.id == int(query)) | (User.name.like(f"%{query}%")) | (User.username.like(f"%{query}%")))
        matching_users = user_query.all()
        
    return render_template('admin_search.html',
                           query=query if query else None,
                           matching_treks=matching_treks,
                           matching_staff=matching_staff,
                           matching_users=matching_users)


# --- Staff Routes ---
@app.route('/staff/dashboard')
@login_required
def staff_dashboard():
    if current_user.role != 'staff':
        flash("Access denied: Staff guide role required.", "danger")
        return redirect(url_for('index'))
    if not current_user.approved:
        logout_user()
        flash("Your account is pending administrator approval.", "warning")
        return redirect(url_for('login'))
        
    treks = Trek.query.filter_by(staff_id=current_user.id).all()
    return render_template('staff_dashboard.html', treks=treks)

@app.route('/staff/trek/edit/<int:trek_id>', methods=['GET', 'POST'])
@login_required
def staff_edit_trek(trek_id):
    if current_user.role != 'staff':
        flash("Access denied: Staff role required.", "danger")
        return redirect(url_for('index'))
    if not current_user.approved:
        logout_user()
        flash("Your account is pending approval.", "warning")
        return redirect(url_for('login'))
        
    trek = Trek.query.get_or_404(trek_id)
    if trek.staff_id != current_user.id:
        flash("Access denied: You are not assigned to manage this trek.", "danger")
        return redirect(url_for('staff_dashboard'))
        
    if request.method == 'POST':
        available_slots = request.form.get('available_slots', '0')
        status = request.form.get('status', 'Open')
        
        trek.available_slots = int(available_slots)
        old_status = trek.status
        trek.status = status
        
        # If status changes to Completed, update bookings
        if status == 'Completed' and old_status != 'Completed':
            bookings = Booking.query.filter_by(trek_id=trek.id, status='Booked').all()
            for booking in bookings:
                booking.status = 'Completed'
                
        db.session.commit()
        flash("Trek successfully updated.", "success")
        return redirect(url_for('staff_dashboard'))
        
    return render_template('staff_edit_trek.html', trek=trek)

@app.route('/staff/trek/users/<int:trek_id>')
@login_required
def staff_trek_users(trek_id):
    if current_user.role != 'staff':
        flash("Access denied: Staff role required.", "danger")
        return redirect(url_for('index'))
    if not current_user.approved:
        logout_user()
        flash("Your account is pending approval.", "warning")
        return redirect(url_for('login'))
        
    trek = Trek.query.get_or_404(trek_id)
    if trek.staff_id != current_user.id:
        flash("Access denied: You are not assigned to this trek.", "danger")
        return redirect(url_for('staff_dashboard'))
        
    bookings = Booking.query.filter_by(trek_id=trek.id).all()
    return render_template('staff_trek_users.html', trek=trek, bookings=bookings)


# --- User Routes ---
@app.route('/user/dashboard')
@login_required
def user_dashboard():
    if current_user.role != 'user':
        flash("Access denied: User role required.", "danger")
        return redirect(url_for('index'))
        
    search_location = request.args.get('location', '').strip()
    filter_difficulty = request.args.get('difficulty', '').strip()
    
    # Base query displays Open treks only
    trek_query = Trek.query.filter_by(status='Open')
    
    if search_location:
        trek_query = trek_query.filter(Trek.location.like(f"%{search_location}%"))
    if filter_difficulty:
        trek_query = trek_query.filter_by(difficulty=filter_difficulty)
        
    treks = trek_query.all()
    bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.id.desc()).all()
    
    return render_template('user_dashboard.html',
                           treks=treks,
                           bookings=bookings,
                           search_location=search_location,
                           filter_difficulty=filter_difficulty)

@app.route('/user/profile', methods=['GET', 'POST'])
@login_required
def user_profile():
    if current_user.role != 'user':
        flash("Access denied: User role required.", "danger")
        return redirect(url_for('index'))
        
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        contact = request.form.get('contact', '').strip()
        
        if not name or not contact:
            flash("Name and Contact details cannot be empty.", "danger")
            return redirect(url_for('user_profile'))
            
        current_user.name = name
        current_user.contact = contact
        db.session.commit()
        flash("Profile updated successfully!", "success")
        return redirect(url_for('user_dashboard'))
        
    return render_template('edit_profile.html')

@app.route('/user/book/<int:trek_id>', methods=['POST'])
@login_required
def book_trek(trek_id):
    if current_user.role != 'user':
        flash("Access denied: User role required.", "danger")
        return redirect(url_for('index'))
        
    trek = Trek.query.get_or_404(trek_id)
    
    # Business Rule Validation
    if trek.status != 'Open':
        flash("This trek is currently closed or completed, and cannot be booked.", "danger")
        return redirect(url_for('user_dashboard'))
        
    if trek.available_slots <= 0:
        flash("This trek has no available slots left.", "danger")
        return redirect(url_for('user_dashboard'))
        
    # Prevent Duplicate Booking for 'Booked' status
    duplicate_booking = Booking.query.filter_by(
        user_id=current_user.id,
        trek_id=trek.id,
        status='Booked'
    ).first()
    
    if duplicate_booking:
        flash("You have already booked this trek.", "warning")
        return redirect(url_for('user_dashboard'))
        
    # Create the Booking record
    new_booking = Booking(
        user_id=current_user.id,
        trek_id=trek.id,
        booking_date=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        status='Booked'
    )
    # Decrement slots
    trek.available_slots -= 1
    
    db.session.add(new_booking)
    db.session.commit()
    
    flash(f"Successfully booked trip: {trek.name}!", "success")
    return redirect(url_for('user_dashboard'))

@app.route('/user/cancel/<int:booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    if current_user.role != 'user':
        flash("Access denied: User role required.", "danger")
        return redirect(url_for('index'))
        
    booking = Booking.query.get_or_404(booking_id)
    
    if booking.user_id != current_user.id:
        flash("Access denied: Unauthorized booking ownership.", "danger")
        return redirect(url_for('user_dashboard'))
        
    if booking.status != 'Booked':
        flash("This booking has already been cancelled or completed.", "danger")
        return redirect(url_for('user_dashboard'))
        
    if booking.trek.status != 'Open':
        flash("You cannot cancel bookings for treks that are closed or completed.", "danger")
        return redirect(url_for('user_dashboard'))
        
    # Cancel and release slot
    booking.status = 'Cancelled'
    booking.trek.available_slots += 1
    db.session.commit()
    
    flash("Booking successfully cancelled. Slot has been restored.", "success")
    return redirect(url_for('user_dashboard'))


# --- Run Application ---
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=True)
