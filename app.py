from flask import Flask
from waitress import serve
from modules.court_manager import court_bp

app = Flask(__name__)
app.secret_key = "your_secret_key"
app.register_blueprint(court_bp, url_prefix="/")

# === Chạy server với Waitress ===
if __name__ == "__main__":
    print("🚀 Khởi động server với Waitress...")
    serve(app, host="0.0.0.0", port=5000, threads=4)