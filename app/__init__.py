"""Flask Application Factory."""

from __future__ import annotations

from flask import Flask, jsonify

from app.config import Config
from app.extensions import db, migrate


def create_app(config_class: type[Config] = Config) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    migrate.init_app(app, db)

    from app.blueprints.api.routes import api_bp
    from app.blueprints.chatbot.routes import chatbot_bp
    from app.blueprints.dashboard.routes import dashboard_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(chatbot_bp, url_prefix="/api")

    @app.errorhandler(400)
    def bad_request(err):
        return jsonify({"error": "bad_request", "message": str(err)}), 400

    @app.errorhandler(404)
    def not_found(err):
        return jsonify({"error": "not_found", "message": "Resource not found"}), 404

    @app.errorhandler(500)
    def internal_error(err):
        return jsonify({"error": "internal_server_error", "message": "Unexpected server error"}), 500

    return app
