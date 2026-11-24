import os

from flask_app import create_app

app = create_app()

if __name__ == "__main__":
    app.jinja_env.auto_reload = True
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")))
