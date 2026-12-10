from datetime import datetime, timezone, timedelta
from flask import Blueprint, request, jsonify
from models import db, StorageRoom, Sensor, SensorReading, Alert
from auth_middleware import jwt_required

rooms_bp = Blueprint('rooms', __name__, url_prefix='/api/rooms')

@rooms_bp.route('', methods=['GET'])
@jwt_required
def list_rooms():
    rooms = StorageRoom.query.order_by(StorageRoom.room_id.asc()).all()
    return jsonify({'rooms': [r.to_dict() for r in rooms]}), 200

@rooms_bp.route('', methods=['POST'])
@jwt_required
def create_room():
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    room_id = data.get('room_id', '').strip().upper()
    storage_type = data.get('storage_type', '').strip()
    min_temp = data.get('min_temp')
    max_temp = data.get('max_temp')
    min_humidity = data.get('min_humidity', 30.0)
    max_humidity = data.get('max_humidity', 75.0)
    description = data.get('description', '').strip()

    if not name or not room_id or min_temp is None or max_temp is None:
        return jsonify({'error': 'name, room_id, min_temp, and max_temp are required'}), 400

    if float(min_temp) >= float(max_temp):
        return jsonify({'error': 'Minimum temperature must be less than maximum temperature'}), 400

    if StorageRoom.query.filter_by(room_id=room_id).first():
        return jsonify({'error': f'Room ID {room_id} already exists'}), 409

    room = StorageRoom(
        room_id=room_id,
        name=name,
        storage_type=storage_type or 'General Cold Storage',
        min_temp=float(min_temp),
        max_temp=float(max_temp),
        min_humidity=float(min_humidity),
        max_humidity=float(max_humidity),
        description=description,
        status='optimal'
    )
    db.session.add(room)
    db.session.commit()

    return jsonify({'message': 'Storage room created successfully', 'room': room.to_dict()}), 201

@rooms_bp.route('/<int:room_id>', methods=['GET'])
@jwt_required
def get_room(room_id):
    room = StorageRoom.query.get_or_404(room_id)
    room_data = room.to_dict()

    # Active alerts in this room
    active_alerts = Alert.query.filter_by(room_id=room.id, status='active').all()
    room_data['active_alerts'] = [a.to_dict() for a in active_alerts]

    return jsonify({'room': room_data}), 200

@rooms_bp.route('/<int:room_id>', methods=['PUT'])
@jwt_required
def update_room(room_id):
    room = StorageRoom.query.get_or_404(room_id)
    data = request.get_json() or {}

    if 'name' in data and data['name'].strip():
        room.name = data['name'].strip()
    if 'storage_type' in data and data['storage_type'].strip():
        room.storage_type = data['storage_type'].strip()
    if 'min_temp' in data:
        room.min_temp = float(data['min_temp'])
    if 'max_temp' in data:
        room.max_temp = float(data['max_temp'])
    if 'min_humidity' in data:
        room.min_humidity = float(data['min_humidity'])
    if 'max_humidity' in data:
        room.max_humidity = float(data['max_humidity'])
    if 'description' in data:
        room.description = data['description'].strip()

    if room.min_temp >= room.max_temp:
        return jsonify({'error': 'Minimum temperature must be less than maximum temperature'}), 400

    db.session.commit()
    return jsonify({'message': 'Storage room updated successfully', 'room': room.to_dict()}), 200

@rooms_bp.route('/<int:room_id>', methods=['DELETE'])
@jwt_required
def delete_room(room_id):
    room = StorageRoom.query.get_or_404(room_id)
    db.session.delete(room)
    db.session.commit()
    return jsonify({'message': f'Storage room {room.name} and related readings were deleted successfully'}), 200

@rooms_bp.route('/<int:room_id>/telemetry', methods=['GET'])
@jwt_required
def get_room_telemetry(room_id):
    room = StorageRoom.query.get_or_404(room_id)
    limit = request.args.get('limit', 100, type=int)
    timeframe = request.args.get('timeframe', '1h') # 1h, 24h, 7d

    now = datetime.now(timezone.utc)
    if timeframe == '24h':
        since = now - timedelta(hours=24)
    elif timeframe == '7d':
        since = now - timedelta(days=7)
    else:
        since = now - timedelta(hours=1)

    readings = SensorReading.query.filter(
        SensorReading.room_id == room_id,
        SensorReading.timestamp >= since
    ).order_by(SensorReading.timestamp.asc()).limit(limit).all()

    # Compute high/low/average stats
    if readings:
        temps = [r.temperature for r in readings]
        hums = [r.humidity for r in readings]
        stats = {
            'min_temp': round(min(temps), 2),
            'max_temp': round(max(temps), 2),
            'avg_temp': round(sum(temps) / len(temps), 2),
            'min_humidity': round(min(hums), 2),
            'max_humidity': round(max(hums), 2),
            'avg_humidity': round(sum(hums) / len(hums), 2),
            'total_points': len(readings)
        }
    else:
        stats = {
            'min_temp': None, 'max_temp': None, 'avg_temp': None,
            'min_humidity': None, 'max_humidity': None, 'avg_humidity': None,
            'total_points': 0
        }

    return jsonify({
        'room_id': room.id,
        'room_name': room.name,
        'min_limit': room.min_temp,
        'max_limit': room.max_temp,
        'readings': [r.to_dict() for r in readings],
        'stats': stats
    }), 200
