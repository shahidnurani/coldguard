from flask import Blueprint, request, jsonify
from models import db, User
from auth_middleware import jwt_required, admin_required

users_bp = Blueprint('users', __name__, url_prefix='/api/users')

@users_bp.route('', methods=['GET'])
@jwt_required
@admin_required
def list_users():
    users = User.query.order_by(User.id.asc()).all()
    return jsonify({'users': [u.to_dict() for u in users]}), 200

@users_bp.route('', methods=['POST'])
@jwt_required
@admin_required
def create_user():
    data = request.get_json() or {}
    username = data.get('username', '').strip()
    email = data.get('email', '').strip().lower()
    password = data.get('password', '')
    full_name = data.get('full_name', '').strip()
    role = data.get('role', 'operator').strip().lower()

    if not username or not email or not password or not full_name:
        return jsonify({'error': 'Username, email, password, and full name are required'}), 400

    if role not in ['admin', 'operator', 'auditor']:
        return jsonify({'error': 'Invalid role. Must be admin, operator, or auditor'}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({'error': f'Username {username} already exists'}), 409

    if User.query.filter_by(email=email).first():
        return jsonify({'error': f'Email {email} is already in use'}), 409

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        role=role,
        is_active=True
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return jsonify({'message': 'User created successfully', 'user': user.to_dict()}), 201

@users_bp.route('/<int:user_id>', methods=['PUT'])
@jwt_required
@admin_required
def update_user(user_id):
    user = User.query.get_or_404(user_id)
    data = request.get_json() or {}

    if 'full_name' in data and data['full_name'].strip():
        user.full_name = data['full_name'].strip()
    if 'email' in data and data['email'].strip():
        new_email = data['email'].strip().lower()
        existing = User.query.filter(User.email == new_email, User.id != user.id).first()
        if existing:
            return jsonify({'error': 'Email is already registered'}), 409
        user.email = new_email
    if 'role' in data and data['role'].lower() in ['admin', 'operator', 'auditor']:
        user.role = data['role'].lower()
    if 'is_active' in data:
        # Prevent self-deactivation of admin
        if user.id == request.current_user.id and not data['is_active']:
            return jsonify({'error': 'Cannot deactivate your own administrator account'}), 400
        user.is_active = bool(data['is_active'])
    if 'password' in data and data['password']:
        if len(data['password']) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        user.set_password(data['password'])

    db.session.commit()
    return jsonify({'message': 'User updated successfully', 'user': user.to_dict()}), 200

@users_bp.route('/<int:user_id>', methods=['DELETE'])
@jwt_required
@admin_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == request.current_user.id:
        return jsonify({'error': 'Cannot delete your own active administrator account'}), 400

    db.session.delete(user)
    db.session.commit()
    return jsonify({'message': f'User {user.username} deleted successfully'}), 200
