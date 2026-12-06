import os
import tempfile
import subprocess
import time
from threading import Lock, BoundedSemaphore
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

INSTALL_LOCK = Lock()
RATE_LOCK = Lock()
REQUEST_SLOTS = BoundedSemaphore(4)

LAST_UPLOAD = 0.0
UPLOAD_INTERVAL = 5


MAX_SIZE = 50 * 1024 * 1024
DEVICE = "emulator-5554"

PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>Android CTF</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body {
            background: #101114;
            color: #eeeeee;
            font-family: monospace;
            max-width: 600px;
            margin: 80px auto;
            padding: 20px;
        }
        .panel {
            background: #191b20;
            border: 1px solid #333;
            padding: 30px;
            border-radius: 12px;
        }
        button {
            background: #eeeeee;
            color: #111;
            border: none;
            padding: 12px 20px;
            cursor: pointer;
            border-radius: 6px;
        }
        pre {
            white-space: pre-wrap;
            overflow-wrap: anywhere;
        }
    </style>
</head>
<body>
    <h1>Android CTF Instance</h1>
    <p>Android 11 | Non-root</p>

    <div class="panel">
        <h2>Install APK</h2>
        <p>Maximum upload size: 50 MB</p>

        <input type="file" id="apk" accept=".apk">
        <button id="install" onclick="upload()">Install</button>

        <pre id="result"></pre>
    </div>

    <script>
        async function upload() {
            const file = document.getElementById("apk").files[0];
            const result = document.getElementById("result");
            const button = document.getElementById("install");

            if (!file) {
                result.textContent = "Select an APK first.";
                return;
            }

            button.disabled = true;
            result.textContent = "Installing APK...";

            try {
                const response = await fetch("/install", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/octet-stream"
                    },
                    body: file
                });

                result.textContent = await response.text();
            } catch (error) {
                result.textContent = "Upload failed.";
            } finally {
                button.disabled = false;
            }
        }
    </script>
</body>
</html>
"""


class LimitedHTTPServer(ThreadingHTTPServer):

    daemon_threads = True

    def process_request(self, request, client_address):
        if not REQUEST_SLOTS.acquire(blocking=False):
            try:
                request.settimeout(1)
                request.sendall(
                    b"HTTP/1.0 503 Service Unavailable\r\n"
                    b"Content-Length: 0\r\n"
                    b"Connection: close\r\n\r\n"
                )
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return

        try:
            super().process_request(request, client_address)
        except Exception:
            REQUEST_SLOTS.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            REQUEST_SLOTS.release()


class Handler(BaseHTTPRequestHandler):

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def respond(self, status, message, content_type="text/plain"):
        data = message.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.respond(200, PAGE, "text/html; charset=utf-8")
        else:
            self.respond(404, "Not found")

    def do_POST(self):
        if self.path != "/install":
            self.respond(404, "Not found")
            return

        if not os.path.exists("/tmp/ctf-ready"):
            self.respond(503, "Android is not ready.")
            return

        if self.headers.get("Content-Type") != "application/octet-stream":
            self.respond(415, "Unsupported content type")
            return

        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.respond(400, "Invalid content length")
            return

        if size <= 0 or size > MAX_SIZE:
            self.respond(413, "Invalid APK size")
            return

        global LAST_UPLOAD

        with RATE_LOCK:
            now = time.monotonic()

            if now - LAST_UPLOAD < UPLOAD_INTERVAL:
                self.respond(429, "Please wait before uploading again.")
                return

            LAST_UPLOAD = now

        path = None

        try:
            with tempfile.NamedTemporaryFile(
                suffix=".apk", delete=False
            ) as apk:

                path = apk.name
                remaining = size
                deadline = time.monotonic() + 120

                while remaining:
                    time_left = deadline - time.monotonic()

                    if time_left <= 0:
                        raise TimeoutError("Upload timed out")

                    self.connection.settimeout(min(30, time_left))

                    chunk = self.rfile.read1(min(65536, remaining))

                    if not chunk:
                        raise ValueError("Incomplete upload")

                    apk.write(chunk)
                    remaining -= len(chunk)

            with INSTALL_LOCK:
                result = subprocess.run(
                    ["adb", "-s", DEVICE, "install", "-r", "-t", path],
                    capture_output=True,
                    text=True,
                    timeout=120
                )

            self.connection.settimeout(30)

            if result.returncode == 0:
                self.respond(200, "APK installed successfully.")
            else:
                self.respond(
                    400,
                    "Installation failed:\n" +
                    result.stdout + result.stderr
                )

        except subprocess.TimeoutExpired:
            self.respond(504, "Installation timed out.")

        except Exception:
            self.respond(400, "Upload or installation failed.")

        finally:
            if path and os.path.exists(path):
                os.unlink(path)


print("[CTF] APK uploader listening on port 8080")

LimitedHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
