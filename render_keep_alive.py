"""
Web wrapper for Render free tier
Runs the bot in a thread + a tiny HTTP server to keep the service alive
"""
import threading
import os
import sys
import logging

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

from http.server import HTTPServer, BaseHTTPRequestHandler

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"NotMani is alive!")
    def log_message(self, format, *args):
        pass

def run_web():
    port = int(os.environ.get("PORT", 8080))
    logger.info(f"Starting web server on port {port}")
    server = HTTPServer(("0.0.0.0", port), Handler)
    server.serve_forever()

if __name__ == "__main__":
    try:
        # Start web server in background
        web_thread = threading.Thread(target=run_web, daemon=True)
        web_thread.start()
        logger.info("Web server started, launching bot...")

        # Import and run bot
        import bot as telegram_bot
        telegram_bot.main()
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)