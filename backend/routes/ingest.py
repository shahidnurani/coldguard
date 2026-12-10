from datetime import datetime, timezone
import json
from flask import Blueprint, request, jsonify, current_app
from models import db, Sensor, StorageRoom, SensorReading, Alert

ingest_bp = Blueprint('ingest', __name__, url_prefix='/api/ingest')

@ingest_bp.route('/sensor-data', methods=['POST'])
def ingest_sensor_data():
    """
    Dedicated Hardware IoT Telemetry Ingestion API for physical ESP32 / Arduino / MQTT Gateways.
    Tags all readings with is_simulated=False, separating actual hardware telemetry from simulation.
    """
    data = request.get_json() or {}
    sensor_code = data.get('sensor_id')
    api_key = request.headers.get('X-Sensor-API-Key') or data.get('api_key')
    temperature = data.get('temperature')
    humidity = data.get('humidity', 50.0)
    battery_level = data.get('battery_level', 100)
    rssi = data.get('rssi')

    if not sensor_code or temperature is None:
        return jsonify({'error': 'Missing required fields: sensor_id and temperature'}), 400

    # Device Authentication
    sensor = Sensor.query.filter_by(sensor_id=sensor_code).first()
    if not sensor:
        return jsonify({'error': f"Unrecognized hardware sensor: {sensor_code}"}), 404

    master_key = current_app.config.get('MASTER_INGESTION_API_KEY')
    if api_key != sensor.api_key and api_key != master_key:
        return jsonify({'error': 'Invalid hardware device API authentication key'}), 403

    now = datetime.now(timezone.utc)
    temp_val = float(temperature)
    hum_val = float(humidity)

    # Mark as actual physical hardware
    sensor.is_simulated = False
    sensor.connection_status = 'online'
    sensor.last_temp = temp_val
    sensor.last_humidity = hum_val
    sensor.last_reading_time = now
    if battery_level is not None:
        sensor.battery_level = int(battery_level)

    # Store genuine reading
    raw_payload = json.dumps({
        'rssi': rssi,
        'battery_level': battery_level,
        'ingest_method': 'HTTP_REST_ESP32',
        'ip': request.remote_addr
    })

    reading = SensorReading(
        sensor_id=sensor.id,
        room_id=sensor.room_id,
        temperature=temp_val,
        humidity=hum_val,
        timestamp=now,
        is_simulated=False,
        raw_payload=raw_payload
    )
    db.session.add(reading)

    # Threshold violation check against room boundaries
    room = sensor.storage_room
    if room:
        if temp_val > room.max_temp:
            severity = 'critical' if temp_val >= (room.max_temp + 2.0) else 'warning'
            msg = f"{severity.upper()}: Hardware sensor {sensor.name} measured {temp_val:.1f}°C, exceeding limit ({room.max_temp:.1f}°C)!"
            alert = Alert(
                room_id=room.id,
                sensor_id=sensor.id,
                alert_type='TEMP_HIGH',
                severity=severity,
                message=msg,
                reading_value=temp_val,
                threshold_value=room.max_temp,
                status='active',
                created_at=now
            )
            db.session.add(alert)
        elif temp_val < room.min_temp:
            severity = 'critical' if temp_val <= (room.min_temp - 2.0) else 'warning'
            msg = f"{severity.upper()}: Hardware sensor {sensor.name} measured {temp_val:.1f}°C, below minimum limit ({room.min_temp:.1f}°C)!"
            alert = Alert(
                room_id=room.id,
                sensor_id=sensor.id,
                alert_type='TEMP_LOW',
                severity=severity,
                message=msg,
                reading_value=temp_val,
                threshold_value=room.min_temp,
                status='active',
                created_at=now
            )
            db.session.add(alert)

    db.session.commit()

    # Emit real-time WebSocket packet to dashboard
    socketio = current_app.extensions.get('socketio')
    if socketio:
        socketio.emit('telemetry_batch', {
            'readings': [{
                'sensor_id': sensor.id,
                'sensor_code': sensor.sensor_id,
                'sensor_name': sensor.name,
                'room_id': room.id if room else None,
                'room_code': room.room_id if room else 'N/A',
                'room_name': room.name if room else 'Unassigned',
                'temperature': temp_val,
                'humidity': hum_val,
                'timestamp': now.isoformat(),
                'is_simulated': False,
                'status': 'online'
            }],
            'timestamp': now.isoformat(),
            'is_simulated': False
        })

    return jsonify({
        'status': 'success',
        'message': 'Hardware sensor telemetry recorded successfully',
        'is_simulated': False,
        'received_at': now.isoformat()
    }), 200

@ingest_bp.route('/device-config/<sensor_code>', methods=['GET'])
def get_device_config(sensor_code):
    """Allows ESP32 to query its assigned operational thresholds and reporting interval on boot"""
    sensor = Sensor.query.filter_by(sensor_id=sensor_code).first()
    if not sensor:
        return jsonify({'error': 'Sensor not found'}), 404

    room = sensor.storage_room
    return jsonify({
        'sensor_id': sensor.sensor_id,
        'sensor_name': sensor.name,
        'room_id': room.room_id if room else None,
        'room_name': room.name if room else None,
        'min_temp': room.min_temp if room else 0.0,
        'max_temp': room.max_temp if room else 10.0,
        'reporting_interval_seconds': 5,
        'server_time': datetime.now(timezone.utc).isoformat()
    }), 200
