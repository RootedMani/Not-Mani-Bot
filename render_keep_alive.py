"""
یه وب سرور ساده که فقط برای خوشحال کردن Render اجرا میشه
بات اصلی توی یه thread جداگانه اجرا میشه
"""
import threading
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
import bot as telegram_bot

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"NotMani is alive!")
    def log_message(self, format, *args):
        pass  # لاگ های HTTP رو خاموش کن

def run_web():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), Handler)
    server.serve_forever()

if __name__ == "__main__":
    # وب سرور رو توی background اجرا کن
    web_thread = threading.Thread(target=run_web, daemon=True)
    web_thread.start()
    # بات اصلی رو اجرا کن
    telegram_bot.main()