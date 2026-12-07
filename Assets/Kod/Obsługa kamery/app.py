
from flask import Flask, jsonify, send_from_directory, render_template_string
import serial
import threading
import os
import time

app = Flask(__name__)

SERIAL_PORT = "/dev/ttyACM0"
BAUD_RATE = 115200

IMAGE_DIR = "/opt/esp32-camera/static"
IMAGE_PATH = os.path.join(IMAGE_DIR, "latest.jpg")

os.makedirs(IMAGE_DIR, exist_ok=True)

serial_lock = threading.Lock()
esp32 = serial.Serial(
    SERIAL_PORT,
    BAUD_RATE,
    timeout=15,
    write_timeout=5
)

time.sleep(2)

HTML = """
<!DOCTYPE html>
<html lang="pl">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>ESP32 Camera</title>
    <style>
        body {
            background: #171717;
            color: white;
            font-family: Arial, sans-serif;
            text-align: center;
            padding: 40px 15px;
        }

        h1 { margin-bottom: 25px; }

        button {
            background: #2563eb;
            color: white;
            border: none;
            padding: 15px 35px;
            font-size: 18px;
            border-radius: 8px;
            cursor: pointer;
        }

        button:disabled {
            background: #555;
            cursor: wait;
        }

        img {
            display: block;
            max-width: 90%;
            width: 640px;
            margin: 30px auto;
            border-radius: 10px;
            border: 2px solid #444;
        }

        #status {
            margin-top: 20px;
            color: #aaa;
        }
    </style>
</head>
<body>

    <h1>ESP32 Camera</h1>

    <button id="capture" onclick="takeSnap()">
        TAKE A SNAP
    </button>

    <p id="status">Ready</p>

    <img id="photo" src="" alt="Camera preview">

    <script>
        async function takeSnap() {
            const button = document.getElementById("capture");
            const status = document.getElementById("status");

            button.disabled = true;
            status.textContent = "Capturing image...";

            try {
                const response = await fetch("/api/capture", {
                    method: "POST"
                });

                const result = await response.json();

                if (!response.ok) {
                    throw new Error(result.error || "Capture failed");
                }

                document.getElementById("photo").src =
                    "/latest.jpg?t=" + Date.now();

                status.textContent = "Image captured successfully!";
            } catch (error) {
                status.textContent = "Error: " + error.message;
            } finally {
                button.disabled = false;
            }
        }
    </script>

</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/capture", methods=["POST"])
def capture():
    try:
        with serial_lock:
            esp32.reset_input_buffer()

            esp32.write(b"CAPTURE\n")
            esp32.flush()

            # Odczytaj nagłówek odpowiedzi
            header = esp32.readline().decode("ascii", errors="ignore").strip()

            if header == "CAPTURE_ERROR":
                return jsonify({"error": "ESP32 could not capture image"}), 500

            if not header.startswith("IMG "):
                return jsonify({
                    "error": f"Invalid ESP32 response: {header}"
                }), 500

            # Odczytaj rozmiar zdjęcia
            image_size = int(header.split()[1])

            if image_size <= 0 or image_size > 5_000_000:
                return jsonify({"error": "Invalid image size"}), 500

            # Odczytaj dokładnie tyle bajtów, ile wysłało ESP32
            image_data = bytearray()

            while len(image_data) < image_size:
                chunk = esp32.read(image_size - len(image_data))

                if not chunk:
                    return jsonify({
                        "error": "Timeout while receiving image"
                    }), 500

                image_data.extend(chunk)

            # Sprawdź JPEG
            if not image_data.startswith(b"\xff\xd8"):
                return jsonify({"error": "Invalid JPEG data"}), 500

            if not image_data.endswith(b"\xff\xd9"):
                return jsonify({"error": "Incomplete JPEG data"}), 500

            # Zapisz zdjęcie
            with open(IMAGE_PATH, "wb") as file:
                file.write(image_data)

        return jsonify({
            "success": True,
            "size": image_size
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/latest.jpg")
def latest_image():
    return send_from_directory(
        IMAGE_DIR,
        "latest.jpg",
        mimetype="image/jpeg"
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        threaded=True
    )
