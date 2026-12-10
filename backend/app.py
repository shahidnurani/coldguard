import os
from flask import Flask, jsonify
from flask_cors import CORS
from flask_socketio import SocketIO
from config import Config
from models import db
from simulator import simulator
from seed import seed_database

# Import Blueprints
from routes.auth import auth_bp
from routes.rooms import rooms_bp
from routes.sensors import sensors_bp
from routes.alerts import alerts_bp
from routes.reports import reports_bp
from routes.users import users_bp
from routes.settings import settings_bp
from routes.ingest import ingest_bp

socketio = SocketIO(cors_allowed_origins="*", async_mode='threading')

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Enable CORS
    CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)

    # Initialize extensions
    db.init_app(app)
    socketio.init_app(app)
    app.extensions['socketio'] = socketio

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(rooms_bp)
    app.register_blueprint(sensors_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(ingest_bp)

    @app.route('/api/health', methods=['GET'])
    def health_check():
        return jsonify({
            'status': 'healthy',
            'system': 'ColdGuard Industrial IoT Server',
            'version': '2.4.0',
            'simulator_active': simulator.running,
            'demo_mode': True
        }), 200

    # SocketIO event handlers
    @socketio.on('connect')
    def handle_connect():
        print("[SocketIO] Client connected to real-time industrial feed.")

    @socketio.on('disconnect')
    def handle_disconnect():
        print("[SocketIO] Client disconnected.")

    # Initialize database tables and seed initial industrial dataset
    with app.app_context():
        db.create_all()
        seed_database(app)

    # Initialize simulator engine
    simulator.init_app(app, socketio)
    simulator.set_interval(app.config['SIMULATION_INTERVAL_SECONDS'])
    if app.config['SIMULATION_ENABLED']:
        simulator.start()

    return app

app = create_app()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"\n=======================================================")
    print(f"  ColdGuard Industrial IoT Backend Server")
    print(f"  Running on: http://localhost:{port}")
    print(f"  Demo Mode: ACTIVE (Thermodynamic Simulator Running)")
    print(f"  Hardware Ingestion API: http://localhost:{port}/api/ingest/sensor-data")
    print(f"=======================================================\n")
    socketio.run(app, host='0.0.0.0', port=port, debug=False, allow_unsafe_werkzeug=True)
