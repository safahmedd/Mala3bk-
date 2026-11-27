from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed, FileRequired
from wtforms import StringField, FloatField, SubmitField
from wtforms.validators import DataRequired, Length
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
from datetime import datetime, timezone

app = Flask(__name__)
app.config['SECRET_KEY'] = 'sports-club-secret-key-2024-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///sports_club.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'gif'}
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# User Model
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'admin', 'coach', or 'player'
    job = db.Column(db.String(100), nullable=True)  # Job title for coaches
    blocked = db.Column(db.Boolean, default=False)
    blocked_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f'<User {self.email} ({self.role}) {"BLOCKED" if self.blocked else ""}>'

# Sport Model
class Sport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    image_filename = db.Column(db.String(200), nullable=True)

# Booking Model
class Booking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    sport_id = db.Column(db.Integer, db.ForeignKey('sport.id'), nullable=False)
    day = db.Column(db.String(20), nullable=False)
    time = db.Column(db.String(20), nullable=False)
    hours = db.Column(db.Integer, nullable=False)
    total_cost = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    status = db.Column(db.String(20), default='confirmed')  # confirmed, cancelled, completed

    user = db.relationship('User')
    sport = db.relationship('Sport')

    def __repr__(self):
        return f'<Booking {self.id}: {self.day} {self.time} ({self.hours}h)>'

# Coaching Request Model
class CoachingRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    coach_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)  # The requested coach
    sport_id = db.Column(db.Integer, db.ForeignKey('sport.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected, completed
    message = db.Column(db.Text, nullable=True)
    requested_date = db.Column(db.String(20), nullable=True)  # Day of the week
    requested_time = db.Column(db.String(20), nullable=True)  # Time slot
    requested_hours = db.Column(db.Integer, nullable=True)   # Duration
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship('User', foreign_keys=[user_id])
    coach = db.relationship('User', foreign_keys=[coach_id])
    sport = db.relationship('Sport')

# Schedule Model for Coaches
class Schedule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    coach_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    day = db.Column(db.String(20), nullable=False)
    time = db.Column(db.String(20), nullable=False)
    activity = db.Column(db.String(100), nullable=False)

    coach = db.relationship('User')

# Rating Model for Coach Ratings
class Rating(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('booking.id'), nullable=True)  # NULL for coaching reviews
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)  # Player who rated
    coach_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5 stars
    review = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship('User', foreign_keys=[user_id])
    coach = db.relationship('User', foreign_keys=[coach_id])
    booking = db.relationship('Booking')

    def __repr__(self):
        return f'<Rating {self.rating} stars for booking {self.booking_id}>'

# Message Model for Coach-Player Communication
class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    coaching_request_id = db.Column(db.Integer, db.ForeignKey('coaching_request.id'), nullable=True)
    subject = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    sender = db.relationship('User', foreign_keys=[sender_id])
    receiver = db.relationship('User', foreign_keys=[receiver_id])
    coaching_request = db.relationship('CoachingRequest')

    def __repr__(self):
        return f'<Message from {self.sender_id} to {self.receiver_id}: {self.subject}>'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# Routes
@app.route('/')
def home():
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        phone = request.form['phone']
        role = request.form['role']

        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'error')
            return redirect(url_for('register'))

        hashed_password = generate_password_hash(password, method='scrypt')
        new_user = User(name=name, email=email, password=hashed_password, phone=phone, role=role)
        db.session.add(new_user)
        db.session.commit()

        login_user(new_user)
        if role == 'coach':
            return redirect(url_for('coach_dashboard'))
        else:
            return redirect(url_for('player_dashboard'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        user = User.query.filter_by(email=email).first()
        if user:
            if user.blocked:
                flash('Your account has been blocked. Please contact administrator.', 'error')
                return redirect(url_for('login'))

            if check_password_hash(user.password, password):
                login_user(user)
                if user.role == 'admin':
                    return redirect(url_for('admin_dashboard'))
                elif user.role == 'coach':
                    return redirect(url_for('coach_dashboard'))
                else:
                    return redirect(url_for('player_dashboard'))
            else:
                flash('Invalid email or password.', 'error')
        else:
            flash('Invalid email or password.', 'error')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('home'))

@app.route('/player_dashboard')
@login_required
def player_dashboard():
    if current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif current_user.role != 'player':
        return redirect(url_for('coach_dashboard'))
    sports = Sport.query.all()
    bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).all()
    ratings = Rating.query.filter_by(user_id=current_user.id).all()
    ratings_dict = {r.booking_id: r for r in ratings}
    rated_booking_ids = list(ratings_dict.keys())

    # Get completed coaching sessions for review
    completed_coaching = CoachingRequest.query.filter_by(
        user_id=current_user.id,
        status='completed'
    ).join(Sport, CoachingRequest.sport_id == Sport.id).join(User, CoachingRequest.coach_id == User.id).add_columns(
        User.name.label('coach_name'),
        Sport.name.label('sport_name'),
        CoachingRequest.id,
        CoachingRequest.coach_id,
        CoachingRequest.requested_date,
        CoachingRequest.requested_time,
        CoachingRequest.requested_hours,
        CoachingRequest.created_at,
        CoachingRequest.updated_at
    ).order_by(CoachingRequest.updated_at.desc()).all()

    # Get existing coaching reviews
    coaching_reviews = Rating.query.filter_by(user_id=current_user.id).filter(Rating.booking_id.is_(None)).all()
    reviewed_coaching_ids = [r.coach_id for r in coaching_reviews if r.booking_id is None]

    return render_template('player_dashboard.html', sports=sports, bookings=bookings, rated_booking_ids=rated_booking_ids, ratings_dict=ratings_dict, completed_coaching=completed_coaching, reviewed_coaching_ids=reviewed_coaching_ids)

@app.route('/coach_dashboard')
@login_required
def coach_dashboard():
    if current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif current_user.role != 'coach':
        return redirect(url_for('player_dashboard'))

    # Get approved coaching requests for this coach
    coaching_sessions = CoachingRequest.query.filter_by(
        coach_id=current_user.id,
        status='approved'
    ).join(Sport, CoachingRequest.sport_id == Sport.id).join(User, CoachingRequest.user_id == User.id).add_columns(
        User.name.label('player_name'),
        Sport.name.label('sport_name'),
        CoachingRequest.id,
        CoachingRequest.user_id,
        CoachingRequest.requested_date,
        CoachingRequest.requested_time,
        CoachingRequest.requested_hours,
        CoachingRequest.created_at
    ).order_by(CoachingRequest.requested_date, CoachingRequest.requested_time).all()

    schedules = Schedule.query.filter_by(coach_id=current_user.id).all()

    # Get approved coaching sessions for timeline
    approved_coaching = CoachingRequest.query.filter_by(
        coach_id=current_user.id,
        status='approved'
    ).join(Sport).add_columns(
        Sport.name.label('sport_name'),
        CoachingRequest.requested_date,
        CoachingRequest.requested_time,
        CoachingRequest.requested_hours
    ).all()

    # Combine schedules and approved coaching for timeline display
    timeline_slots = []
    for schedule in schedules:
        timeline_slots.append({
            'day': schedule.day,
            'time': schedule.time,
            'activity': schedule.activity,
            'type': 'schedule'
        })

    for coaching in approved_coaching:
        timeline_slots.append({
            'day': coaching.requested_date,
            'time': coaching.requested_time,
            'activity': f'Coaching: {coaching.sport_name}',
            'type': 'coaching'
        })

    # Calculate real stats
    total_sessions = len(schedules) + len(approved_coaching)
    total_hours = sum(s.requested_hours for s in approved_coaching) + len(schedules) * 2  # Assuming 2 hours per schedule session
    athletes_trained = total_sessions * 5  # Estimate

    # Calculate average rating
    ratings = Rating.query.filter_by(coach_id=current_user.id).all()
    avg_rating = round(sum(r.rating for r in ratings) / len(ratings), 1) if ratings else 0

    stats = {
        'total_sessions': total_sessions,
        'total_hours': total_hours,
        'athletes_trained': athletes_trained,
        'avg_rating': avg_rating
    }

    return render_template('coach_dashboard.html', schedules=timeline_slots, coaching_sessions=coaching_sessions, stats=stats)

@app.route('/book/<int:sport_id>', methods=['POST'])
@login_required
def book_sport(sport_id):
    data = request.get_json()
    day = data['day']
    time = data['time']
    hours = data['hours']
    sport = Sport.query.get_or_404(sport_id)
    total_cost = hours * sport.price

    # Check if slot is available (simplified)
    existing_booking = Booking.query.filter_by(sport_id=sport_id, day=day, time=time).first()
    if existing_booking:
        return jsonify({'success': False, 'message': 'Slot already booked'})

    booking = Booking(user_id=current_user.id, sport_id=sport_id, day=day, time=time, hours=hours, total_cost=total_cost)
    db.session.add(booking)
    db.session.commit()

    return jsonify({'success': True, 'message': 'Booking confirmed'})

@app.route('/request_coaching/<int:sport_id>', methods=['POST'])
@login_required
def request_coaching(sport_id):
    data = request.get_json()
    coach_id = data.get('coach_id')
    requested_date = data.get('date')
    requested_time = data.get('time')
    requested_hours = data.get('hours', 1)

    # Check if user already has a pending request for this sport
    existing_request = CoachingRequest.query.filter_by(
        user_id=current_user.id,
        sport_id=sport_id,
        status='pending'
    ).first()

    if existing_request:
        return jsonify({
            'success': False,
            'message': 'You already have a pending coaching request for this sport.',
            'type': 'warning'
        })

    # Create new coaching request
    coaching_request = CoachingRequest(
        user_id=current_user.id,
        coach_id=coach_id if coach_id else None,
        sport_id=sport_id,
        status='pending',
        requested_date=requested_date,
        requested_time=requested_time,
        requested_hours=requested_hours
    )
    db.session.add(coaching_request)
    db.session.commit()

    if coach_id:
        coach = User.query.get(coach_id)
        message = f'Coaching session with {coach.name} on {requested_date} at {requested_time} requested successfully. We will review it and contact you soon.'
    else:
        message = f'Coaching session on {requested_date} at {requested_time} requested successfully. We will review it and contact you soon.'

    return jsonify({
        'success': True,
        'message': message,
        'type': 'success'
    })

@app.route('/admin_dashboard')
@login_required
def admin_dashboard():
    if current_user.role != 'admin':
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('home'))

    users = User.query.all()
    bookings = Booking.query.join(User).join(Sport).add_columns(
        User.name.label('user_name'),
        Sport.name.label('sport_name'),
        Booking.day,
        Booking.time,
        Booking.hours,
        Booking.total_cost,
        Booking.created_at,
        Booking.status
    ).order_by(Booking.created_at.desc()).all()

    # Get coaching requests with user, sport, and coach info
    from sqlalchemy.orm import aliased
    UserAlias = aliased(User)
    coaching_requests = CoachingRequest.query.join(User, CoachingRequest.user_id == User.id).join(Sport).outerjoin(UserAlias, CoachingRequest.coach_id == UserAlias.id).add_columns(
        User.name.label('user_name'),
        User.email.label('user_email'),
        Sport.name.label('sport_name'),
        UserAlias.name.label('coach_name'),
        CoachingRequest.id,
        CoachingRequest.status,
        CoachingRequest.created_at,
        CoachingRequest.updated_at
    ).order_by(CoachingRequest.created_at.desc()).all()

    sports = Sport.query.all()

    stats = {
        'total_users': User.query.count(),
        'total_players': User.query.filter_by(role='player').count(),
        'total_coaches': User.query.filter_by(role='coach').count(),
        'total_bookings': Booking.query.count(),
        'total_coaching_requests': CoachingRequest.query.count(),
        'pending_coaching_requests': CoachingRequest.query.filter_by(status='pending').count(),
        'total_revenue': db.session.query(db.func.sum(Booking.total_cost)).scalar() or 0
    }

    return render_template('admin_dashboard.html', users=users, bookings=bookings, coaching_requests=coaching_requests, sports=sports, stats=stats)

@app.route('/admin/users/<int:user_id>/delete', methods=['POST'])
@login_required
def delete_user(user_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash('Cannot delete your own account.', 'error')
        return redirect(url_for('admin_dashboard'))

    db.session.delete(user)
    db.session.commit()
    flash(f'User {user.name} deleted successfully.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/sports/add', methods=['POST'])
@login_required
def add_sport():
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    name = request.form['name']
    description = request.form['description']
    price = float(request.form['price'])

    # Handle file upload
    image_filename = None
    if 'image' in request.files:
        file = request.files['image']
        if file and file.filename != '' and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Add timestamp to prevent filename conflicts
            timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
            filename = f"{timestamp}_{filename}"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            image_filename = filename

    new_sport = Sport(name=name, description=description, price=price, image_filename=image_filename)
    db.session.add(new_sport)
    db.session.commit()

    flash('Sport added successfully!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/sports/<int:sport_id>/delete', methods=['POST'])
@login_required
def delete_sport(sport_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    sport = Sport.query.get_or_404(sport_id)
    db.session.delete(sport)
    db.session.commit()

    flash('Sport deleted successfully!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/sports/<int:sport_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_sport(sport_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    sport = Sport.query.get_or_404(sport_id)

    if request.method == 'POST':
        name = request.form['name']
        description = request.form['description']
        price = float(request.form['price'])

        # Handle file upload
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                timestamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
                filename = f"{timestamp}_{filename}"
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(file_path)
                sport.image_filename = filename

        sport.name = name
        sport.description = description
        sport.price = price
        db.session.commit()

        flash('Sport updated successfully!', 'success')
        return redirect(url_for('admin_dashboard'))

    return render_template('edit_sport.html', sport=sport)

@app.route('/admin/users/add', methods=['POST'])
@login_required
def add_user():
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    name = request.form['name']
    email = request.form['email']
    password = request.form['password']
    phone = request.form['phone']
    role = request.form['role']
    job = request.form.get('job') if role == 'coach' else None

    if User.query.filter_by(email=email).first():
        flash('Email already registered.', 'error')
        return redirect(url_for('admin_dashboard'))

    hashed_password = generate_password_hash(password, method='scrypt')
    new_user = User(name=name, email=email, password=hashed_password, phone=phone, role=role, job=job)
    db.session.add(new_user)
    db.session.commit()

    flash(f'User {name} added successfully!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users/<int:user_id>/update_role', methods=['POST'])
@login_required
def update_user_role(user_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    user = User.query.get_or_404(user_id)
    new_role = request.form['role']

    # Prevent admin from demoting themselves to non-admin
    if user.id == current_user.id and new_role != 'admin':
        flash('Cannot change your own role.', 'error')
        return redirect(url_for('admin_dashboard'))

    user.role = new_role
    db.session.commit()

    flash(f'User {user.name} role updated to {new_role.title()}.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users/<int:user_id>/reset_password', methods=['POST'])
@login_required
def reset_user_password(user_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash('Cannot reset your own password.', 'error')
        return redirect(url_for('admin_dashboard'))

    # Reset password to default (user's email)
    default_password = user.email.split('@')[0]  # Use part before @ as default password
    hashed_password = generate_password_hash(default_password, method='scrypt')
    user.password = hashed_password
    db.session.commit()

    flash(f'Password for {user.name} reset to: {default_password}', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users/<int:user_id>/block', methods=['POST'])
@login_required
def block_user(user_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash('Cannot block your own account.', 'error')
        return redirect(url_for('admin_dashboard'))

    if user.blocked:
        flash('User is already blocked.', 'warning')
        return redirect(url_for('admin_dashboard'))

    user.blocked = True
    user.blocked_at = datetime.now(timezone.utc)
    db.session.commit()

    flash(f'User {user.name} has been blocked.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/users/<int:user_id>/unblock', methods=['POST'])
@login_required
def unblock_user(user_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    user = User.query.get_or_404(user_id)
    if not user.blocked:
        flash('User is not blocked.', 'warning')
        return redirect(url_for('admin_dashboard'))

    user.blocked = False
    user.blocked_at = None
    db.session.commit()

    flash(f'User {user.name} has been unblocked.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/blocked_users')
@login_required
def blocked_users():
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    blocked_users = User.query.filter_by(blocked=True).all()
    return render_template('blocked_users.html', blocked_users=blocked_users)

@app.route('/admin/coaching_requests/<int:request_id>/approve', methods=['POST'])
@login_required
def approve_coaching_request(request_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    coaching_request = CoachingRequest.query.get_or_404(request_id)
    coaching_request.status = 'approved'
    coaching_request.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    # Send notification to user (in real app, this would be an email)
    flash(f'Coaching request for {coaching_request.user.name} has been approved.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/coaching_requests/<int:request_id>/reject', methods=['POST'])
@login_required
def reject_coaching_request(request_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    coaching_request = CoachingRequest.query.get_or_404(request_id)
    coaching_request.status = 'rejected'
    coaching_request.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    flash(f'Coaching request for {coaching_request.user.name} has been rejected.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/coaching_requests/<int:request_id>/delete', methods=['POST'])
@login_required
def delete_coaching_request(request_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    coaching_request = CoachingRequest.query.get_or_404(request_id)
    db.session.delete(coaching_request)
    db.session.commit()

    flash('Coaching request deleted successfully.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/complete_coaching/<int:request_id>', methods=['POST'])
@login_required
def complete_coaching(request_id):
    if current_user.role != 'coach':
        flash('Access denied.', 'error')
        return redirect(url_for('coach_dashboard'))

    coaching_request = CoachingRequest.query.get_or_404(request_id)
    if coaching_request.coach_id != current_user.id:
        flash('Access denied.', 'error')
        return redirect(url_for('coach_dashboard'))

    coaching_request.status = 'completed'
    coaching_request.updated_at = datetime.now(timezone.utc)
    db.session.commit()

    flash('Coaching session marked as completed.', 'success')
    return redirect(url_for('coach_dashboard'))

@app.route('/rate_coach/<int:booking_id>', methods=['POST'])
@login_required
def rate_coach(booking_id):
    if current_user.role != 'player':
        flash('Only players can rate coaches.', 'error')
        return redirect(url_for('player_dashboard'))

    booking = Booking.query.get_or_404(booking_id)
    if booking.user_id != current_user.id:
        flash('You can only rate your own bookings.', 'error')
        return redirect(url_for('player_dashboard'))

    if booking.status != 'completed':
        flash('You can only rate completed bookings.', 'error')
        return redirect(url_for('player_dashboard'))

    # Check if already rated
    existing_rating = Rating.query.filter_by(booking_id=booking_id).first()
    if existing_rating:
        flash('You have already rated this session.', 'warning')
        return redirect(url_for('player_dashboard'))

    rating_value = int(request.form['rating'])
    review = request.form.get('review', '').strip()

    # Find the coach for this booking (assuming coach is assigned, but in this app, bookings are just for sports, not specifically coaches)
    # In this app, coaching requests are separate. For rating, we need to find if there was a coach involved.
    # For simplicity, perhaps assume the coach is from coaching request if approved.
    # But to make it work, maybe allow rating if there was a coaching request for that sport.

    # For now, let's assume we need to find the coach. But since bookings don't have coach_id, perhaps from coaching request.
    coaching_request = CoachingRequest.query.filter_by(
        user_id=current_user.id,
        sport_id=booking.sport_id,
        status='approved'
    ).first()

    if not coaching_request:
        flash('No coach was assigned for this booking.', 'error')
        return redirect(url_for('player_dashboard'))

    new_rating = Rating(
        booking_id=booking_id,
        user_id=current_user.id,
        coach_id=coaching_request.coach_id,
        rating=rating_value,
        review=review if review else None
    )
    db.session.add(new_rating)
    db.session.commit()

    flash('Thank you for your feedback!', 'success')
    return redirect(url_for('player_dashboard'))

@app.route('/review_coaching/<int:request_id>', methods=['POST'])
@login_required
def review_coaching(request_id):
    if current_user.role != 'player':
        flash('Only players can review coaching sessions.', 'error')
        return redirect(url_for('player_dashboard'))

    coaching_request = CoachingRequest.query.get_or_404(request_id)
    if coaching_request.user_id != current_user.id:
        flash('You can only review your own coaching sessions.', 'error')
        return redirect(url_for('player_dashboard'))

    if coaching_request.status != 'completed':
        flash('You can only review completed coaching sessions.', 'error')
        return redirect(url_for('player_dashboard'))

    # Check if already reviewed
    existing_review = Rating.query.filter_by(
        user_id=current_user.id,
        coach_id=coaching_request.coach_id,
        booking_id=None  # Coaching reviews don't have booking_id
    ).first()
    if existing_review:
        flash('You have already reviewed this coach.', 'warning')
        return redirect(url_for('player_dashboard'))

    rating_value = int(request.form['rating'])
    review = request.form.get('review', '').strip()

    new_rating = Rating(
        booking_id=-1,  # Use -1 for coaching reviews (dummy booking_id)
        user_id=current_user.id,
        coach_id=coaching_request.coach_id,
        rating=rating_value,
        review=review if review else None
    )
    db.session.add(new_rating)
    db.session.commit()

    flash('Thank you for your feedback on the coaching session!', 'success')
    return redirect(url_for('player_dashboard'))

@app.route('/admin/bookings/<int:booking_id>/complete', methods=['POST'])
@login_required
def complete_booking(booking_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('home'))

    booking = Booking.query.get_or_404(booking_id)
    booking.status = 'completed'
    db.session.commit()

    flash('Booking marked as completed.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/api/coach_stats')
@login_required
def get_coach_stats():
    if current_user.role != 'coach':
        return jsonify({'error': 'Access denied'}), 403

    schedules = Schedule.query.filter_by(coach_id=current_user.id).all()
    total_sessions = len(schedules)
    total_hours = total_sessions * 2
    athletes_trained = total_sessions * 5

    ratings = Rating.query.filter_by(coach_id=current_user.id).all()
    avg_rating = round(sum(r.rating for r in ratings) / len(ratings), 1) if ratings else 0

    return jsonify({
        'total_sessions': total_sessions,
        'total_hours': total_hours,
        'athletes_trained': athletes_trained,
        'avg_rating': avg_rating
    })

@app.route('/messages')
@login_required
def messages():
    # Get received messages
    received_messages = Message.query.filter_by(receiver_id=current_user.id).order_by(Message.created_at.desc()).all()

    # Get sent messages
    sent_messages = Message.query.filter_by(sender_id=current_user.id).order_by(Message.created_at.desc()).all()

    return render_template('messages.html', received_messages=received_messages, sent_messages=sent_messages)

@app.route('/messages/send/<int:user_id>', methods=['GET', 'POST'])
@login_required
def send_message(user_id):
    receiver = User.query.get_or_404(user_id)

    # Check if they can message each other (coach-player relationship)
    can_message = False
    if current_user.role == 'coach' and receiver.role == 'player':
        # Coach can message players they have approved coaching requests with
        coaching_request = CoachingRequest.query.filter_by(
            coach_id=current_user.id,
            user_id=receiver.id,
            status='approved'
        ).first()
        can_message = coaching_request is not None
    elif current_user.role == 'player' and receiver.role == 'coach':
        # Player can message coaches they have approved coaching requests with
        coaching_request = CoachingRequest.query.filter_by(
            user_id=current_user.id,
            coach_id=receiver.id,
            status='approved'
        ).first()
        can_message = coaching_request is not None

    if not can_message:
        flash('You can only message coaches/players with approved coaching sessions.', 'error')
        return redirect(url_for('messages'))

    if request.method == 'POST':
        subject = request.form['subject']
        content = request.form['content']

        message = Message(
            sender_id=current_user.id,
            receiver_id=user_id,
            subject=subject,
            content=content
        )
        db.session.add(message)
        db.session.commit()

        flash('Message sent successfully!', 'success')
        return redirect(url_for('messages'))

    return render_template('send_message.html', receiver=receiver)

@app.route('/messages/<int:message_id>')
@login_required
def view_message(message_id):
    message = Message.query.get_or_404(message_id)

    # Check if user can view this message
    if message.sender_id != current_user.id and message.receiver_id != current_user.id:
        flash('Access denied.', 'error')
        return redirect(url_for('messages'))

    # Mark as read if receiver is viewing
    if message.receiver_id == current_user.id and not message.is_read:
        message.is_read = True
        db.session.commit()

    return render_template('view_message.html', message=message)

@app.route('/messages/<int:message_id>/reply', methods=['GET', 'POST'])
@login_required
def reply_message(message_id):
    original_message = Message.query.get_or_404(message_id)

    # Check if user can reply to this message
    if original_message.receiver_id != current_user.id:
        flash('You can only reply to messages sent to you.', 'error')
        return redirect(url_for('messages'))

    if request.method == 'POST':
        subject = request.form['subject']
        content = request.form['content']

        reply = Message(
            sender_id=current_user.id,
            receiver_id=original_message.sender_id,
            subject=subject,
            content=content
        )
        db.session.add(reply)
        db.session.commit()

        flash('Reply sent successfully!', 'success')
        return redirect(url_for('messages'))

    # Pre-fill subject with "Re: "
    reply_subject = f"Re: {original_message.subject}" if not original_message.subject.startswith("Re:") else original_message.subject

    return render_template('reply_message.html', original_message=original_message, reply_subject=reply_subject)

@app.route('/contact_player/<int:player_id>')
@login_required
def contact_player(player_id):
    if current_user.role != 'coach':
        flash('Only coaches can contact players.', 'error')
        return redirect(url_for('coach_dashboard'))

    player = User.query.get_or_404(player_id)

    # Check if coach has approved coaching session with this player
    coaching_request = CoachingRequest.query.filter_by(
        coach_id=current_user.id,
        user_id=player_id,
        status='approved'
    ).first()

    if not coaching_request:
        flash('You can only contact players with approved coaching sessions.', 'error')
        return redirect(url_for('coach_dashboard'))

    return redirect(url_for('send_message', user_id=player_id))

@app.route('/api/coaches/<sport_name>')
@login_required
def get_coaches_for_sport(sport_name):
    coaches = User.query.filter_by(role='coach', job=sport_name).all()
    coaches_data = []
    for coach in coaches:
        # Calculate average rating
        ratings = Rating.query.filter_by(coach_id=coach.id).all()
        avg_rating = sum(r.rating for r in ratings) / len(ratings) if ratings else 0
        coaches_data.append({
            'id': coach.id,
            'name': coach.name,
            'experience': 'Professional Coach',  # Could be expanded
            'rating': round(avg_rating, 1),
            'bio': f'Certified coach specializing in {sport_name}',
            'image': f'https://placehold.co/150x150/3b82f6/ffffff?text={coach.name[:2].upper()}'
        })
    return jsonify(coaches_data)

if __name__ == '__main__':
    with app.app_context():
        # Recreate database to fix schema changes
        db.drop_all()
        db.create_all()

        # Seed admin user
        if not User.query.filter_by(email='admin@test.com').first():
            admin_password = generate_password_hash('admin', method='scrypt')
            admin_user = User(
                name='Administrator',
                email='admin@test.com',
                password=admin_password,
                phone='000-000-0000',
                role='admin'
            )
            db.session.add(admin_user)
            db.session.commit()

        # Seed some data
        if not Sport.query.first():
            sports_data = [
                {'name': 'Football Field', 'description': 'Standard grass field available for 5-a-side and 7-a-side matches.', 'price': 50.0, 'image_filename': None},
                {'name': 'Basketball Court', 'description': 'Indoor court for matches, practice, and group sessions.', 'price': 40.0, 'image_filename': None},
                {'name': 'Tennis Court', 'description': 'Outdoor clay court, perfect for singles and doubles games.', 'price': 60.0, 'image_filename': None},
                {'name': 'Swimming Pool', 'description': 'Olympic-sized lanes for training and recreational use.', 'price': 70.0, 'image_filename': None},
                {'name': 'Yoga Studio', 'description': 'Quiet, mirrored studio for group classes and private sessions.', 'price': 30.0, 'image_filename': None},
            ]
            for sport_data in sports_data:
                sport = Sport(**sport_data)
                db.session.add(sport)
            db.session.commit()
    app.run(debug=True)

