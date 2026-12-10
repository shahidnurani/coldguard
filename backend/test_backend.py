from app import create_app
from models import db, User, StorageRoom, Sensor, Alert

app = create_app()

with app.app_context():
    print("Testing ColdGuard Backend...")
    user_count = User.query.count()
    room_count = StorageRoom.query.count()
    sensor_count = Sensor.query.count()
    alert_count = Alert.query.count()

    print(f"Users in DB: {user_count}")
    print(f"Rooms in DB: {room_count}")
    print(f"Sensors in DB: {sensor_count}")
    print(f"Alerts in DB: {alert_count}")

    # Check admin auth
    admin = User.query.filter_by(username='admin').first()
    assert admin is not None, "Admin user not found"
    assert admin.check_password('ColdGuard2026!'), "Admin password verification failed"
    print("Admin authentication check: PASSED!")

    print("ALL BACKEND CHECKS PASSED SUCCESSFULLY!")
