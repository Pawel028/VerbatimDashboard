"""Production entry point:  gunicorn voc.dashboard.wsgi:server"""
from voc.dashboard.app import create_app

app = create_app()
server = app.server
