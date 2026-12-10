import math
import random
from datetime import datetime, timezone, timedelta
from models import db, User, StorageRoom, Sensor, SensorReading, Alert, SystemSettings

def seed_database(app):
    with app.app_context():
        # Check if already seeded
        if User.query.first():
            print("[Database] Existing records found. Skipping initial seeding.")
            return

        print("[Database] Seeding ColdGuard industrial dataset...")

        # 1. Users
        admin = User(
            username='admin',
            email='admin@coldguard.io',
            full_name='Alex Vance (Chief Facilities Engineer)',
            role='admin',
            is_active=True
        )
        admin.set_password('ColdGuard2026!')
        db.session.add(admin)

        operator = User(
            username='operator',
            email='operator@coldguard.io',
            full_name='Sarah Jenkins (Cold Chain Quality Lead)',
            role='operator',
            is_active=True
        )
        operator.set_password('Operator2026!')
        db.session.add(operator)

        # 2. System Settings
        settings = SystemSettings(
            company_name='ColdGuard Global Logistics & Biopharma',
            temp_unit='C',
            alert_email_notifications=True,
            simulation_enabled=True,
            simulation_speed=3.5,
            theme='dark'
        )
        db.session.add(settings)

        # 3. Storage Rooms
        rooms_data = [
            {
                'room_id': 'ROOM-01',
                'name': 'Deep Freeze Biologics Repository',
                'storage_type': 'Ultra-Cold Pharma (-25°C to -15°C)',
                'min_temp': -25.0,
                'max_temp': -15.0,
                'min_humidity': 20.0,
                'max_humidity': 50.0,
                'description': 'Certified ultra-low cryogenic storage for bio-samples, blood plasma, and active enzymes.',
                'status': 'optimal'
            },
            {
                'room_id': 'ROOM-02',
                'name': 'Vaccine & Immunization Vault',
                'storage_type': 'WHO Cold Chain (2°C to 8°C)',
                'min_temp': 2.0,
                'max_temp': 8.0,
                'min_humidity': 35.0,
                'max_humidity': 65.0,
                'description': 'Strict WHO compliance cold vault storing temperature-sensitive viral vaccines and insulin.',
                'status': 'optimal'
            },
            {
                'room_id': 'ROOM-03',
                'name': 'Dairy & Perishable Meat Cold Room',
                'storage_type': 'Commercial Food Chill (0°C to 4°C)',
                'min_temp': 0.0,
                'max_temp': 4.0,
                'min_humidity': 75.0,
                'max_humidity': 90.0,
                'description': 'High-humidity commercial refrigeration for meat cuts, pasteurized milk, and cheese wheels.',
                'status': 'warning'
            },
            {
                'room_id': 'ROOM-04',
                'name': 'Fresh Horticultural Warehouse',
                'storage_type': 'Post-Harvest Climate (8°C to 12°C)',
                'min_temp': 8.0,
                'max_temp': 12.0,
                'min_humidity': 80.0,
                'max_humidity': 95.0,
                'description': 'Controlled atmosphere warehouse for fresh fruits, citrus, berries, and leafy greens.',
                'status': 'optimal'
            }
        ]

        created_rooms = []
        for rd in rooms_data:
            room = StorageRoom(**rd)
            db.session.add(room)
            created_rooms.append(room)
        db.session.flush()

        # 4. Sensors
        sensors_data = [
            # Room 1
            {'sensor_id': 'ESP32-DS18B20-R1A', 'name': 'Biologics Core Cryo Probe', 'sensor_type': 'DS18B20', 'room_id': created_rooms[0].id, 'battery': 100, 'temp': -20.4, 'hum': 32.0},
            {'sensor_id': 'ESP32-PT100-R1B', 'name': 'Biologics Ceiling Redundant', 'sensor_type': 'PT100', 'room_id': created_rooms[0].id, 'battery': 98, 'temp': -19.8, 'hum': 34.0},
            # Room 2
            {'sensor_id': 'ESP32-DS18B20-R2A', 'name': 'Vaccine Tray Digital Thermometer', 'sensor_type': 'DS18B20', 'room_id': created_rooms[1].id, 'battery': 95, 'temp': 4.8, 'hum': 48.0},
            {'sensor_id': 'ESP32-DHT22-R2B', 'name': 'Vaccine Room Ambient DHT22', 'sensor_type': 'DHT22', 'room_id': created_rooms[1].id, 'battery': 92, 'temp': 5.2, 'hum': 50.5},
            # Room 3
            {'sensor_id': 'ESP32-DS18B20-R3A', 'name': 'Meat Storage Primary Probe', 'sensor_type': 'DS18B20', 'room_id': created_rooms[2].id, 'battery': 88, 'temp': 4.3, 'hum': 88.0}, # Slight warning
            {'sensor_id': 'ESP32-DHT22-R3B', 'name': 'Dairy Rack Relative Humidity', 'sensor_type': 'DHT22', 'room_id': created_rooms[2].id, 'battery': 91, 'temp': 3.9, 'hum': 84.0},
            # Room 4
            {'sensor_id': 'ESP32-DHT22-R4A', 'name': 'Horticulture Sensor Station A', 'sensor_type': 'DHT22', 'room_id': created_rooms[3].id, 'battery': 96, 'temp': 9.8, 'hum': 86.0},
            {'sensor_id': 'ESP32-DS18B20-R4B', 'name': 'Produce Loading Dock Probe', 'sensor_type': 'DS18B20', 'room_id': created_rooms[3].id, 'battery': 94, 'temp': 10.2, 'hum': 85.0},
        ]

        created_sensors = []
        for sd in sensors_data:
            s = Sensor(
                sensor_id=sd['sensor_id'],
                name=sd['name'],
                sensor_type=sd['sensor_type'],
                room_id=sd['room_id'],
                api_key=f"CG-HW-KEY-{sd['sensor_id']}",
                connection_status='online',
                battery_level=sd['battery'],
                last_reading_time=datetime.now(timezone.utc),
                last_temp=sd['temp'],
                last_humidity=sd['hum'],
                is_simulated=True
            )
            db.session.add(s)
            created_sensors.append(s)
        db.session.flush()

        # 5. Pre-generate 24 hours of realistic historical telemetry (48 data points per room)
        now = datetime.now(timezone.utc)
        print("[Database] Generating 24-hour historical telemetry curves...")

        for s in created_sensors:
            room = StorageRoom.query.get(s.room_id)
            target_t = (room.min_temp + room.max_temp) / 2.0
            amp_t = (room.max_temp - room.min_temp) * 0.28
            target_h = (room.min_humidity + room.max_humidity) / 2.0

            for i in range(48, 0, -1):
                pt_time = now - timedelta(minutes=i * 30)
                # Sinusoidal diurnal wave + periodic compressor cycle
                wave = math.sin((48 - i) / 4.0) * amp_t
                noise = random.uniform(-0.15, 0.15)
                reading_t = round(target_t + wave + noise, 2)
                reading_h = round(target_h + (math.cos((48 - i) / 5.0) * 4.0) + random.uniform(-0.5, 0.5), 1)

                reading = SensorReading(
                    sensor_id=s.id,
                    room_id=room.id,
                    temperature=reading_t,
                    humidity=reading_h,
                    timestamp=pt_time,
                    is_simulated=True,
                    raw_payload='{"simulated": true, "voltage": 3.3}'
                )
                db.session.add(reading)

        # 6. Realistic Alert Records
        alerts_data = [
            {
                'room_id': created_rooms[2].id,
                'sensor_id': created_sensors[4].id,
                'alert_type': 'TEMP_HIGH',
                'severity': 'warning',
                'message': 'WARNING: Temperature 4.3°C in Dairy & Perishable Meat Cold Room exceeded safe threshold (4.0°C).',
                'reading_value': 4.3,
                'threshold_value': 4.0,
                'status': 'active',
                'created_at': now - timedelta(minutes=18),
            },
            {
                'room_id': created_rooms[1].id,
                'sensor_id': created_sensors[2].id,
                'alert_type': 'TEMP_HIGH',
                'severity': 'critical',
                'message': 'CRITICAL: Temperature 8.9°C detected during pallet restocking door event.',
                'reading_value': 8.9,
                'threshold_value': 8.0,
                'status': 'resolved',
                'acknowledged_by': 'Sarah Jenkins',
                'resolved_by': 'Alex Vance',
                'created_at': now - timedelta(hours=6, minutes=40),
                'resolved_at': now - timedelta(hours=6, minutes=15),
            },
            {
                'room_id': created_rooms[0].id,
                'sensor_id': created_sensors[1].id,
                'alert_type': 'HUMIDITY_HIGH',
                'severity': 'warning',
                'message': 'WARNING: Humidity 52.1% in Deep Freeze Biologics Repository exceeded limit (50.0%).',
                'reading_value': 52.1,
                'threshold_value': 50.0,
                'status': 'acknowledged',
                'acknowledged_by': 'Sarah Jenkins',
                'created_at': now - timedelta(hours=14),
            }
        ]

        for ad in alerts_data:
            alert = Alert(**ad)
            db.session.add(alert)

        db.session.commit()
        print("[Database] Seeding completed successfully. Ready for industrial operations.")
