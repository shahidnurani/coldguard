import time
import random
import threading
from datetime import datetime, timezone
from models import db, StorageRoom, Sensor, SensorReading, Alert

class ThermalSimulator:
    def __init__(self, app=None, socketio=None):
        self.app = app
        self.socketio = socketio
        self.running = False
        self.thread = None
        self.interval = 3.5  # seconds between ticks
        self.lock = threading.Lock()
        
        # State per room: {room_id: {'compressor_on': True, 'door_open_ticks': 0, 'failure_mode': None}}
        self.room_states = {}

    def init_app(self, app, socketio):
        self.app = app
        self.socketio = socketio

    def start(self):
        with self.lock:
            if not self.running:
                self.running = True
                self.thread = threading.Thread(target=self._run_loop, daemon=True)
                self.thread.start()
                print("[Simulator] Thermal IoT simulation engine started.")

    def stop(self):
        with self.lock:
            self.running = False
            print("[Simulator] Thermal IoT simulation engine stopped.")

    def set_interval(self, seconds: float):
        self.interval = max(1.0, min(60.0, float(seconds)))

    def trigger_anomaly(self, room_id: int, anomaly_type: str):
        """Manually trigger anomalies like 'door_open', 'compressor_failure', 'defrost_spike'"""
        with self.lock:
            if room_id not in self.room_states:
                self.room_states[room_id] = {'compressor_on': True, 'door_open_ticks': 0, 'failure_mode': None}
            
            if anomaly_type == 'door_open':
                self.room_states[room_id]['door_open_ticks'] = 8  # lasts 8 ticks
            elif anomaly_type == 'compressor_failure':
                self.room_states[room_id]['failure_mode'] = 'cooling_loss'
            elif anomaly_type == 'clear_anomaly':
                self.room_states[room_id]['door_open_ticks'] = 0
                self.room_states[room_id]['failure_mode'] = None
            elif anomaly_type == 'defrost_cycle':
                self.room_states[room_id]['door_open_ticks'] = 4

    def _get_room_state(self, room_id: int):
        if room_id not in self.room_states:
            self.room_states[room_id] = {
                'compressor_on': True,
                'door_open_ticks': 0,
                'failure_mode': None
            }
        return self.room_states[room_id]

    def _run_loop(self):
        while self.running:
            try:
                if self.app:
                    with self.app.app_context():
                        self._simulate_tick()
            except Exception as e:
                print(f"[Simulator Error] Exception in tick: {e}")
            time.sleep(self.interval)

    def _simulate_tick(self):
        rooms = StorageRoom.query.all()
        now = datetime.now(timezone.utc)
        tick_updates = []

        for room in rooms:
            state = self._get_room_state(room.id)
            sensors = Sensor.query.filter_by(room_id=room.id, is_simulated=True).all()
            if not sensors:
                continue

            target_temp = (room.min_temp + room.max_temp) / 2.0
            target_humidity = (room.min_humidity + room.max_humidity) / 2.0

            for sensor in sensors:
                if sensor.connection_status == 'offline':
                    continue

                curr_temp = sensor.last_temp if sensor.last_temp is not None else target_temp
                curr_hum = sensor.last_humidity if sensor.last_humidity is not None else target_humidity

                # Thermodynamic evolution
                if state['door_open_ticks'] > 0:
                    # Door is open: rapid heat & humidity ingress
                    state['door_open_ticks'] -= 1
                    delta_t = random.uniform(0.6, 1.2)
                    delta_h = random.uniform(1.0, 2.5)
                elif state['failure_mode'] == 'cooling_loss':
                    # Compressor failure: steady heat ingress
                    delta_t = random.uniform(0.3, 0.7)
                    delta_h = random.uniform(0.2, 0.8)
                else:
                    # Normal thermodynamic cycle (hysteresis)
                    if curr_temp >= (room.max_temp - 0.4):
                        state['compressor_on'] = True
                    elif curr_temp <= (room.min_temp + 0.4):
                        state['compressor_on'] = False

                    if state['compressor_on']:
                        delta_t = -random.uniform(0.08, 0.22)
                        delta_h = -random.uniform(0.05, 0.15)
                    else:
                        delta_t = random.uniform(0.06, 0.18)
                        delta_h = random.uniform(0.05, 0.15)

                # Add micro-fluctuation noise
                noise_t = random.uniform(-0.04, 0.04)
                noise_h = random.uniform(-0.15, 0.15)

                new_temp = round(curr_temp + delta_t + noise_t, 2)
                new_hum = round(max(10.0, min(99.0, curr_hum + delta_h + noise_h)), 2)

                # Update Sensor record
                sensor.last_temp = new_temp
                sensor.last_humidity = new_hum
                sensor.last_reading_time = now

                # Persist reading in DB
                reading = SensorReading(
                    sensor_id=sensor.id,
                    room_id=room.id,
                    temperature=new_temp,
                    humidity=new_hum,
                    timestamp=now,
                    is_simulated=True,
                    raw_payload=f'{{"simulated": true, "voltage": 3.3, "rssi": -65}}'
                )
                db.session.add(reading)

                # Check threshold breaches and create alerts
                self._check_alerts(room, sensor, new_temp, new_hum, now)

                tick_updates.append({
                    'sensor_id': sensor.id,
                    'sensor_code': sensor.sensor_id,
                    'sensor_name': sensor.name,
                    'room_id': room.id,
                    'room_code': room.room_id,
                    'room_name': room.name,
                    'temperature': new_temp,
                    'humidity': new_hum,
                    'timestamp': now.isoformat(),
                    'is_simulated': True,
                    'status': sensor.connection_status
                })

            # Re-evaluate room safety status
            active_alerts = Alert.query.filter_by(room_id=room.id, status='active').all()
            has_critical = any(a.severity == 'critical' for a in active_alerts)
            has_warning = any(a.severity == 'warning' for a in active_alerts)

            if has_critical:
                room.status = 'critical'
            elif has_warning:
                room.status = 'warning'
            else:
                room.status = 'optimal'

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            print(f"[Simulator Commit Error]: {e}")

        # Broadcast real-time update via Socket.IO
        if self.socketio and tick_updates:
            try:
                self.socketio.emit('telemetry_batch', {
                    'readings': tick_updates,
                    'timestamp': now.isoformat(),
                    'is_simulated': True
                })
            except Exception as e:
                print(f"[Simulator Broadcast Error]: {e}")

    def _check_alerts(self, room: StorageRoom, sensor: Sensor, temp: float, hum: float, now: datetime):
        # Temperature breach check
        temp_alert_type = None
        severity = 'warning'
        msg = ''
        thresh = 0.0

        if temp > room.max_temp:
            temp_alert_type = 'TEMP_HIGH'
            thresh = room.max_temp
            if temp >= (room.max_temp + 1.8):
                severity = 'critical'
                msg = f"CRITICAL: Temperature {temp:.1f}°C in {room.name} exceeded maximum threshold of {room.max_temp:.1f}°C!"
            else:
                severity = 'warning'
                msg = f"WARNING: Temperature {temp:.1f}°C in {room.name} is above allowable threshold ({room.max_temp:.1f}°C)."
        elif temp < room.min_temp:
            temp_alert_type = 'TEMP_LOW'
            thresh = room.min_temp
            if temp <= (room.min_temp - 1.8):
                severity = 'critical'
                msg = f"CRITICAL: Temperature {temp:.1f}°C in {room.name} dropped below minimum threshold of {room.min_temp:.1f}°C!"
            else:
                severity = 'warning'
                msg = f"WARNING: Temperature {temp:.1f}°C in {room.name} dropped below allowable threshold ({room.min_temp:.1f}°C)."

        if temp_alert_type:
            # Check if active alert already exists for this room & type
            existing = Alert.query.filter_by(
                room_id=room.id,
                alert_type=temp_alert_type,
                status='active'
            ).first()

            if not existing:
                new_alert = Alert(
                    room_id=room.id,
                    sensor_id=sensor.id,
                    alert_type=temp_alert_type,
                    severity=severity,
                    message=msg,
                    reading_value=temp,
                    threshold_value=thresh,
                    status='active',
                    created_at=now
                )
                db.session.add(new_alert)
                db.session.flush()

                if self.socketio:
                    self.socketio.emit('new_alert', new_alert.to_dict())
            else:
                # Update existing alert reading and escalate severity if needed
                existing.reading_value = temp
                if severity == 'critical' and existing.severity != 'critical':
                    existing.severity = 'critical'
                    existing.message = msg
                    if self.socketio:
                        self.socketio.emit('alert_updated', existing.to_dict())
        else:
            # Auto-resolve temperature alert if back in safe bounds
            resolved_alerts = Alert.query.filter(
                Alert.room_id == room.id,
                Alert.alert_type.in_(['TEMP_HIGH', 'TEMP_LOW']),
                Alert.status == 'active'
            ).all()
            for al in resolved_alerts:
                al.status = 'resolved'
                al.resolved_by = 'Automated Safety System'
                al.resolved_at = now
                if self.socketio:
                    self.socketio.emit('alert_resolved', al.to_dict())

        # Humidity breach check
        hum_alert_type = None
        hum_msg = ''
        hum_thresh = 0.0
        if hum > room.max_humidity:
            hum_alert_type = 'HUMIDITY_HIGH'
            hum_thresh = room.max_humidity
            hum_msg = f"WARNING: Humidity {hum:.1f}% in {room.name} exceeded max limit ({room.max_humidity:.1f}%)."
        elif hum < room.min_humidity:
            hum_alert_type = 'HUMIDITY_LOW'
            hum_thresh = room.min_humidity
            hum_msg = f"WARNING: Humidity {hum:.1f}% in {room.name} fell below min limit ({room.min_humidity:.1f}%)."

        if hum_alert_type:
            existing_hum = Alert.query.filter_by(
                room_id=room.id,
                alert_type=hum_alert_type,
                status='active'
            ).first()
            if not existing_hum:
                h_alert = Alert(
                    room_id=room.id,
                    sensor_id=sensor.id,
                    alert_type=hum_alert_type,
                    severity='warning',
                    message=hum_msg,
                    reading_value=hum,
                    threshold_value=hum_thresh,
                    status='active',
                    created_at=now
                )
                db.session.add(h_alert)
                db.session.flush()
                if self.socketio:
                    self.socketio.emit('new_alert', h_alert.to_dict())

simulator = ThermalSimulator()
