from flask import Flask

from app.plugins import init_optional_plugins
from app.vite import init_vite
from config import Config


def create_app(config_class: type[Config] = Config) -> Flask:
    """Create and configure an application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    if (
        app.config["APP_ENV"] == "production"
        and app.config["SECRET_KEY"] == "change-me-before-production"
    ):
        raise RuntimeError("Set SECRET_KEY to a strong random value in production.")

    from app.errors import bp as errors_bp
    from app.main import bp as main_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(errors_bp)
    init_vite(app)
    init_optional_plugins(app)

    return app
