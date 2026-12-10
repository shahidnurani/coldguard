from flask import Blueprint, request, jsonify
from models import db, SystemSettings
from auth_middleware import jwt_required
from simulator import simulator

settings_bp = Blueprint('settings', __name__, url_prefix='/api/settings')

@settings_bp.route('', methods=['GET'])
@jwt_required
def get_settings():
    settings = SystemSettings.query.first()
    if not settings:
        settings = SystemSettings()
        db.session.add(settings)
        db.session.commit()

    data = settings.to_dict()
    data['simulator_active'] = simulator.running
    data['simulator_interval'] = simulator.interval
    return jsonify({'settings': data}), 200

@settings_bp.route('', methods=['PUT'])
@jwt_required
def update_settings():
    settings = SystemSettings.query.first()
    if not settings:
        settings = SystemSettings()
        db.session.add(settings)

    data = request.get_json() or {}
    if 'company_name' in data and data['company_name'].strip():
        settings.company_name = data['company_name'].strip()
    if 'temp_unit' in data and data['temp_unit'] in ['C', 'F']:
        settings.temp_unit = data['temp_unit']
    if 'alert_email_notifications' in data:
        settings.alert_email_notifications = bool(data['alert_email_notifications'])
    if 'theme' in data and data['theme'] in ['dark', 'light']:
        settings.theme = data['theme']
    if 'simulation_enabled' in data:
        settings.simulation_enabled = bool(data['simulation_enabled'])
        if settings.simulation_enabled and not simulator.running:
            simulator.start()
        elif not settings.simulation_enabled and simulator.running:
            simulator.stop()
    if 'simulation_speed' in data:
        spd = float(data['simulation_speed'])
        settings.simulation_speed = spd
        simulator.set_interval(spd)

    db.session.commit()
    res = settings.to_dict()
    res['simulator_active'] = simulator.running
    res['simulator_interval'] = simulator.interval
    return jsonify({'message': 'Settings saved successfully', 'settings': res}), 200

@settings_bp.route('/simulation/toggle', methods=['POST'])
@jwt_required
def toggle_simulation():
    if simulator.running:
        simulator.stop()
        active = False
    else:
        simulator.start()
        active = True

    settings = SystemSettings.query.first()
    if settings:
        settings.simulation_enabled = active
        db.session.commit()

    return jsonify({
        'message': f"Simulation {'started' if active else 'stopped'}",
        'simulator_active': active
    }), 200

@settings_bp.route('/simulation/anomaly', methods=['POST'])
@jwt_required
def trigger_anomaly():
    data = request.get_json() or {}
    room_id = data.get('room_id')
    anomaly_type = data.get('anomaly_type', 'door_open') # 'door_open', 'compressor_failure', 'defrost_cycle', 'clear_anomaly'

    if not room_id:
        return jsonify({'error': 'room_id is required'}), 400

    simulator.trigger_anomaly(int(room_id), anomaly_type)
    return jsonify({
        'message': f"Injected '{anomaly_type}' anomaly simulation into Room #{room_id}",
        'room_id': room_id,
        'anomaly_type': anomaly_type
    }), 200
