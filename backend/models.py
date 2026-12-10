from datetime import datetime, timezone
import bcrypt
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='operator')  # 'admin', 'operator', 'auditor'
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    last_login = db.Column(db.DateTime, nullable=True)

    def set_password(self, password: str):
        salt = bcrypt.gensalt()
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

    def check_password(self, password: str) -> bool:
        if not self.password_hash:
            return False
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'full_name': self.full_name,
            'role': self.role,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'last_login': self.last_login.isoformat() if self.last_login else None,
        }


class StorageRoom(db.Model):
    __tablename__ = 'storage_rooms'

    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.String(50), unique=True, nullable=False, index=True) # e.g. "ROOM-01"
    name = db.Column(db.String(120), nullable=False)
    storage_type = db.Column(db.String(80), nullable=False) # e.g. "Vaccine Cold Room (2°C - 8°C)"
    min_temp = db.Column(db.Float, nullable=False) # e.g. 2.0
    max_temp = db.Column(db.Float, nullable=False) # e.g. 8.0
    min_humidity = db.Column(db.Float, nullable=False, default=40.0) # e.g. 40%
    max_humidity = db.Column(db.Float, nullable=False, default=70.0) # e.g. 70%
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(30), default='optimal', nullable=False) # 'optimal', 'warning', 'critical'
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    sensors = db.relationship('Sensor', backref='storage_room', lazy='dynamic', cascade='all, delete-orphan')
    readings = db.relationship('SensorReading', backref='storage_room', lazy='dynamic', cascade='all, delete-orphan')
    alerts = db.relationship('Alert', backref='storage_room', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        sensor_list = [s.to_dict(include_room=False) for s in self.sensors.all()]
        active_sensor_count = sum(1 for s in sensor_list if s.get('connection_status') == 'online')
        
        # Latest reading for quick overview
        latest_reading = self.readings.order_by(SensorReading.timestamp.desc()).first()

        return {
            'id': self.id,
            'room_id': self.room_id,
            'name': self.name,
            'storage_type': self.storage_type,
            'min_temp': self.min_temp,
            'max_temp': self.max_temp,
            'min_humidity': self.min_humidity,
            'max_humidity': self.max_humidity,
            'description': self.description or '',
            'status': self.status,
            'sensor_count': len(sensor_list),
            'active_sensor_count': active_sensor_count,
            'sensors': sensor_list,
            'current_temp': round(latest_reading.temperature, 2) if latest_reading else None,
            'current_humidity': round(latest_reading.humidity, 2) if latest_reading else None,
            'last_reading_time': latest_reading.timestamp.isoformat() if latest_reading else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }


class Sensor(db.Model):
    __tablename__ = 'sensors'

    id = db.Column(db.Integer, primary_key=True)
    sensor_id = db.Column(db.String(60), unique=True, nullable=False, index=True) # e.g. "ESP32-DS18B20-01"
    name = db.Column(db.String(120), nullable=False)
    sensor_type = db.Column(db.String(40), nullable=False) # 'DS18B20', 'DHT22', 'PT100', 'COMBINED'
    room_id = db.Column(db.Integer, db.ForeignKey('storage_rooms.id', ondelete='CASCADE'), nullable=False, index=True)
    api_key = db.Column(db.String(80), nullable=False, default='CG-SENSOR-KEY-DEFAULT')
    connection_status = db.Column(db.String(30), default='online', nullable=False) # 'online', 'warning', 'offline'
    battery_level = db.Column(db.Integer, default=100) # 0-100 percentage
    last_reading_time = db.Column(db.DateTime, nullable=True)
    last_temp = db.Column(db.Float, nullable=True)
    last_humidity = db.Column(db.Float, nullable=True)
    is_simulated = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    readings = db.relationship('SensorReading', backref='sensor', lazy='dynamic', cascade='all, delete-orphan')
    alerts = db.relationship('Alert', backref='sensor', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self, include_room=True):
        data = {
            'id': self.id,
            'sensor_id': self.sensor_id,
            'name': self.name,
            'sensor_type': self.sensor_type,
            'room_id': self.room_id,
            'api_key': self.api_key,
            'connection_status': self.connection_status,
            'battery_level': self.battery_level,
            'last_reading_time': self.last_reading_time.isoformat() if self.last_reading_time else None,
            'last_temp': round(self.last_temp, 2) if self.last_temp is not None else None,
            'last_humidity': round(self.last_humidity, 2) if self.last_humidity is not None else None,
            'is_simulated': self.is_simulated,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
        if include_room and self.storage_room:
            data['room_name'] = self.storage_room.name
            data['room_code'] = self.storage_room.room_id
        return data


class SensorReading(db.Model):
    __tablename__ = 'sensor_readings'

    id = db.Column(db.Integer, primary_key=True)
    sensor_id = db.Column(db.Integer, db.ForeignKey('sensors.id', ondelete='CASCADE'), nullable=False, index=True)
    room_id = db.Column(db.Integer, db.ForeignKey('storage_rooms.id', ondelete='CASCADE'), nullable=False, index=True)
    temperature = db.Column(db.Float, nullable=False)
    humidity = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    is_simulated = db.Column(db.Boolean, default=True, nullable=False)
    raw_payload = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'sensor_id': self.sensor_id,
            'sensor_code': self.sensor.sensor_id if self.sensor else None,
            'room_id': self.room_id,
            'room_code': self.storage_room.room_id if self.storage_room else None,
            'room_name': self.storage_room.name if self.storage_room else None,
            'temperature': round(self.temperature, 2),
            'humidity': round(self.humidity, 2),
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'is_simulated': self.is_simulated,
        }


class Alert(db.Model):
    __tablename__ = 'alerts'

    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('storage_rooms.id', ondelete='CASCADE'), nullable=False, index=True)
    sensor_id = db.Column(db.Integer, db.ForeignKey('sensors.id', ondelete='CASCADE'), nullable=True, index=True)
    alert_type = db.Column(db.String(50), nullable=False) # 'TEMP_HIGH', 'TEMP_LOW', 'HUMIDITY_HIGH', 'HUMIDITY_LOW', 'SENSOR_OFFLINE'
    severity = db.Column(db.String(20), nullable=False) # 'critical', 'warning', 'info'
    message = db.Column(db.String(255), nullable=False)
    reading_value = db.Column(db.Float, nullable=True)
    threshold_value = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(20), default='active', nullable=False, index=True) # 'active', 'acknowledged', 'resolved'
    acknowledged_by = db.Column(db.String(80), nullable=True)
    resolved_by = db.Column(db.String(80), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    resolved_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'room_id': self.room_id,
            'room_name': self.storage_room.name if self.storage_room else 'Unknown Room',
            'room_code': self.storage_room.room_id if self.storage_room else 'N/A',
            'sensor_id': self.sensor_id,
            'sensor_name': self.sensor.name if self.sensor else 'System Check',
            'sensor_code': self.sensor.sensor_id if self.sensor else 'N/A',
            'alert_type': self.alert_type,
            'severity': self.severity,
            'message': self.message,
            'reading_value': round(self.reading_value, 2) if self.reading_value is not None else None,
            'threshold_value': round(self.threshold_value, 2) if self.threshold_value is not None else None,
            'status': self.status,
            'acknowledged_by': self.acknowledged_by,
            'resolved_by': self.resolved_by,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None,
        }


class SystemSettings(db.Model):
    __tablename__ = 'system_settings'

    id = db.Column(db.Integer, primary_key=True)
    company_name = db.Column(db.String(120), default='ColdGuard Logistics & Pharma Storage')
    temp_unit = db.Column(db.String(10), default='C') # 'C' or 'F'
    alert_email_notifications = db.Column(db.Boolean, default=True)
    simulation_enabled = db.Column(db.Boolean, default=True)
    simulation_speed = db.Column(db.Float, default=3.5) # interval in seconds
    auto_refresh_interval = db.Column(db.Integer, default=5)
    theme = db.Column(db.String(20), default='dark')
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            'id': self.id,
            'company_name': self.company_name,
            'temp_unit': self.temp_unit,
            'alert_email_notifications': self.alert_email_notifications,
            'simulation_enabled': self.simulation_enabled,
            'simulation_speed': self.simulation_speed,
            'auto_refresh_interval': self.auto_refresh_interval,
            'theme': self.theme,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
