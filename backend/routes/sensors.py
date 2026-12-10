import secrets
from flask import Blueprint, request, jsonify
from models import db, Sensor, StorageRoom
from auth_middleware import jwt_required

sensors_bp = Blueprint('sensors', __name__, url_prefix='/api/sensors')

@sensors_bp.route('', methods=['GET'])
@jwt_required
def list_sensors():
    room_id = request.args.get('room_id', type=int)
    query = Sensor.query
    if room_id:
        query = query.filter_by(room_id=room_id)
    sensors = query.order_by(Sensor.id.asc()).all()
    return jsonify({'sensors': [s.to_dict(include_room=True) for s in sensors]}), 200

@sensors_bp.route('', methods=['POST'])
@jwt_required
def create_sensor():
    data = request.get_json() or {}
    sensor_id = data.get('sensor_id', '').strip().upper()
    name = data.get('name', '').strip()
    sensor_type = data.get('sensor_type', 'DS18B20').strip()
    room_id = data.get('room_id')
    is_simulated = data.get('is_simulated', True)

    if not sensor_id or not name or not room_id:
        return jsonify({'error': 'sensor_id, name, and room_id are required'}), 400

    room = StorageRoom.query.get(room_id)
    if not room:
        return jsonify({'error': 'Assigned storage room not found'}), 404

    if Sensor.query.filter_by(sensor_id=sensor_id).first():
        return jsonify({'error': f'Sensor ID {sensor_id} is already registered'}), 409

    api_key = f"CG-KEY-{secrets.token_hex(12).upper()}"

    sensor = Sensor(
        sensor_id=sensor_id,
        name=name,
        sensor_type=sensor_type,
        room_id=room_id,
        api_key=api_key,
        connection_status='online',
        battery_level=100,
        is_simulated=bool(is_simulated),
        last_temp=(room.min_temp + room.max_temp) / 2.0,
        last_humidity=(room.min_humidity + room.max_humidity) / 2.0
    )
    db.session.add(sensor)
    db.session.commit()

    return jsonify({'message': 'Sensor registered successfully', 'sensor': sensor.to_dict()}), 201

@sensors_bp.route('/<int:sensor_id>', methods=['GET'])
@jwt_required
def get_sensor(sensor_id):
    sensor = Sensor.query.get_or_404(sensor_id)
    return jsonify({'sensor': sensor.to_dict()}), 200

@sensors_bp.route('/<int:sensor_id>', methods=['PUT'])
@jwt_required
def update_sensor(sensor_id):
    sensor = Sensor.query.get_or_404(sensor_id)
    data = request.get_json() or {}

    if 'name' in data and data['name'].strip():
        sensor.name = data['name'].strip()
    if 'sensor_type' in data and data['sensor_type'].strip():
        sensor.sensor_type = data['sensor_type'].strip()
    if 'room_id' in data:
        new_room = StorageRoom.query.get(data['room_id'])
        if not new_room:
            return jsonify({'error': 'Target storage room does not exist'}), 404
        sensor.room_id = data['room_id']
    if 'connection_status' in data and data['connection_status'] in ['online', 'offline', 'warning']:
        sensor.connection_status = data['connection_status']
    if 'is_simulated' in data:
        sensor.is_simulated = bool(data['is_simulated'])

    db.session.commit()
    return jsonify({'message': 'Sensor updated successfully', 'sensor': sensor.to_dict()}), 200

@sensors_bp.route('/<int:sensor_id>', methods=['DELETE'])
@jwt_required
def delete_sensor(sensor_id):
    sensor = Sensor.query.get_or_404(sensor_id)
    db.session.delete(sensor)
    db.session.commit()
    return jsonify({'message': f'Sensor {sensor.name} was successfully removed'}), 200

@sensors_bp.route('/<int:sensor_id>/regenerate-key', methods=['POST'])
@jwt_required
def regenerate_key(sensor_id):
    sensor = Sensor.query.get_or_404(sensor_id)
    new_key = f"CG-KEY-{secrets.token_hex(12).upper()}"
    sensor.api_key = new_key
    db.session.commit()
    return jsonify({'message': 'Hardware authentication key rotated successfully', 'api_key': new_key}), 200
