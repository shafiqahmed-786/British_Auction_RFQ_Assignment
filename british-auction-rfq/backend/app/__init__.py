import os

from flask import Flask

from .config import Config
from .models import db


def create_app(config_class=Config):
    app = Flask(__name__, template_folder="../../frontend/templates",
                static_folder="../../frontend/static")
    app.config.from_object(config_class)

    db_path = app.config["SQLALCHEMY_DATABASE_URI"].replace("sqlite:///", "")
    if db_path and db_path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    db.init_app(app)

    from .routes.api import api_bp
    from .routes.pages import pages_bp
    app.register_blueprint(api_bp)
    app.register_blueprint(pages_bp)

    with app.app_context():
        db.create_all()
    return app
