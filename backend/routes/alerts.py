from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from models import db, Alert, StorageRoom
from auth_middleware import jwt_required

alerts_bp = Blueprint('alerts', __name__, url_prefix='/api/alerts')

@alerts_bp.route('', methods=['GET'])
@jwt_required
def list_alerts():
    status = request.args.get('status') # 'active', 'acknowledged', 'resolved', or None for all
    severity = request.args.get('severity') # 'critical', 'warning', 'info'
    room_id = request.args.get('room_id', type=int)
    limit = request.args.get('limit', 100, type=int)

    query = Alert.query

    if status and status != 'all':
        query = query.filter_by(status=status)
    if severity and severity != 'all':
        query = query.filter_by(severity=severity)
    if room_id:
        query = query.filter_by(room_id=room_id)

    alerts = query.order_by(Alert.created_at.desc()).limit(limit).all()

    # Calculate global counters
    total_active = Alert.query.filter_by(status='active').count()
    critical_active = Alert.query.filter_by(status='active', severity='critical').count()
    warning_active = Alert.query.filter_by(status='active', severity='warning').count()

    return jsonify({
        'alerts': [a.to_dict() for a in alerts],
        'counts': {
            'total_active': total_active,
            'critical': critical_active,
            'warning': warning_active,
        }
    }), 200

@alerts_bp.route('/<int:alert_id>/acknowledge', methods=['POST'])
@jwt_required
def acknowledge_alert(alert_id):
    alert = Alert.query.get_or_404(alert_id)
    alert.status = 'acknowledged'
    alert.acknowledged_by = request.current_user.full_name or request.current_user.username
    db.session.commit()
    return jsonify({'message': f'Alert #{alert.id} acknowledged', 'alert': alert.to_dict()}), 200

@alerts_bp.route('/<int:alert_id>/resolve', methods=['POST'])
@jwt_required
def resolve_alert(alert_id):
    alert = Alert.query.get_or_404(alert_id)
    alert.status = 'resolved'
    alert.resolved_by = request.current_user.full_name or request.current_user.username
    alert.resolved_at = datetime.now(timezone.utc)
    db.session.commit()
    return jsonify({'message': f'Alert #{alert.id} marked as resolved', 'alert': alert.to_dict()}), 200

@alerts_bp.route('/acknowledge-all', methods=['POST'])
@jwt_required
def acknowledge_all():
    active_alerts = Alert.query.filter_by(status='active').all()
    user_name = request.current_user.full_name or request.current_user.username
    for a in active_alerts:
        a.status = 'acknowledged'
        a.acknowledged_by = user_name
    db.session.commit()
    return jsonify({'message': f'Successfully acknowledged {len(active_alerts)} alerts'}), 200

@alerts_bp.route('/resolve-all', methods=['POST'])
@jwt_required
def resolve_all():
    unresolved = Alert.query.filter(Alert.status.in_(['active', 'acknowledged'])).all()
    now = datetime.now(timezone.utc)
    user_name = request.current_user.full_name or request.current_user.username
    for a in unresolved:
        a.status = 'resolved'
        a.resolved_by = user_name
        a.resolved_at = now
    db.session.commit()
    return jsonify({'message': f'Successfully resolved {len(unresolved)} alerts'}), 200

@alerts_bp.route('/<int:alert_id>', methods=['DELETE'])
@jwt_required
def delete_alert(alert_id):
    alert = Alert.query.get_or_404(alert_id)
    db.session.delete(alert)
    db.session.commit()
    return jsonify({'message': f'Alert record #{alert.id} deleted'}), 200
