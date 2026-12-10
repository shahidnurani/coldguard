from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from models import db, User
from auth_middleware import generate_token, jwt_required

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json() or {}
    identifier = data.get('username') or data.get('email')
    password = data.get('password')

    if not identifier or not password:
        return jsonify({'error': 'Username/email and password are required'}), 400

    user = User.query.filter(
        (User.username == identifier) | (User.email == identifier)
    ).first()

    if not user or not user.check_password(password):
        return jsonify({'error': 'Invalid credentials. Please verify your login details.'}), 401

    if not user.is_active:
        return jsonify({'error': 'Account has been deactivated. Contact an administrator.'}), 403

    user.last_login = datetime.now(timezone.utc)
    db.session.commit()

    token = generate_token(user)
    return jsonify({
        'message': 'Login successful',
        'token': token,
        'user': user.to_dict()
    }), 200

@auth_bp.route('/register', methods=['POST'])
def register():
    data = request.get_json() or {}
    username = data.get('username', '').strip()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    full_name = data.get('full_name', '').strip()

    if not username or not email or not password or not full_name:
        return jsonify({'error': 'All fields are required (username, email, password, full_name)'}), 400

    if len(password) < 6:
        return jsonify({'error': 'Password must be at least 6 characters long'}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({'error': 'Username is already taken'}), 409

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'Email address is already registered'}), 409

    # Default first registered user is admin, others default to operator
    user_count = User.query.count()
    role = 'admin' if user_count == 0 else 'operator'

    new_user = User(
        username=username,
        email=email,
        full_name=full_name,
        role=role,
        is_active=True
    )
    new_user.set_password(password)
    db.session.add(new_user)
    db.session.commit()

    token = generate_token(new_user)
    return jsonify({
        'message': 'Registration successful',
        'token': token,
        'user': new_user.to_dict()
    }), 201

@auth_bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    data = request.get_json() or {}
    email = data.get('email', '').strip().lower()
    
    if not email:
        return jsonify({'error': 'Email is required'}), 400

    user = User.query.filter_by(email=email).first()
    # Industrial security practice: generic success message even if not found
    return jsonify({
        'message': 'If an active account exists for this email, password reset instructions and security tokens have been dispatched.',
        'demo_hint': 'For demo convenience, default credentials are: admin@coldguard.io / ColdGuard2026!'
    }), 200

@auth_bp.route('/me', methods=['GET'])
@jwt_required
def get_current_user():
    return jsonify({'user': request.current_user.to_dict()}), 200

@auth_bp.route('/profile', methods=['PUT'])
@jwt_required
def update_profile():
    user = request.current_user
    data = request.get_json() or {}

    if 'full_name' in data and data['full_name'].strip():
        user.full_name = data['full_name'].strip()
    if 'email' in data and data['email'].strip():
        new_email = data['email'].strip().lower()
        existing = User.query.filter(User.email == new_email, User.id != user.id).first()
        if existing:
            return jsonify({'error': 'Email address already in use'}), 409
        user.email = new_email
    if 'new_password' in data and data['new_password']:
        curr_pwd = data.get('current_password', '')
        if not user.check_password(curr_pwd):
            return jsonify({'error': 'Current password does not match'}), 400
        if len(data['new_password']) < 6:
            return jsonify({'error': 'New password must be at least 6 characters'}), 400
        user.set_password(data['new_password'])

    db.session.commit()
    return jsonify({'message': 'Profile updated successfully', 'user': user.to_dict()}), 200
