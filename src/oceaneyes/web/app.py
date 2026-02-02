"""Flask application factory for OceanEyes."""

from flask import Flask, render_template

from ..db.repository import Repository


def create_app(db_path: str = "oceaneyes.db") -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "oceaneyes-local-app"
    app.config["DB_PATH"] = db_path

    app.repository = Repository(db_path)

    from .routes import bp

    app.register_blueprint(bp)

    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html"), 404

    return app
