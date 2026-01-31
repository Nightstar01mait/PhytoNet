# =========================================================
# PhytoNet – FINAL REAL SENSOR CODE (NO SOIL pH)
# Raspberry Pi Pico W
# =========================================================

import network
import socket
import time
import json
import machine
import urequests as requests
from machine import Pin, ADC, UART
import dht

# ================= CONFIG =================

BACKEND_IP = "192.168.1.140"
BACKEND_PORT = 5000

SENSOR_URL = f"http://{BACKEND_IP}:{BACKEND_PORT}/sensor-data"
NPK_URL    = f"http://{BACKEND_IP}:{BACKEND_PORT}/npk-data"
HEARTBEAT_URL = f"http://{BACKEND_IP}:{BACKEND_PORT}/device-heartbeat"

PLANT_ID = 27
HEADERS = {"Content-Type": "application/json"}

# WiFi AP setup
AP_SSID = "PhytoNet-Setup"
AP_PASS = "phytonet123"
CONFIG_FILE = "wifi.json"

SENSOR_INTERVAL = 10
HEARTBEAT_INTERVAL = 15

# ================= WIFI =================

def load_wifi():
    try:
        with open(CONFIG_FILE) as f:
            return json.load(f)
    except:
        return None

def save_wifi(ssid, password):
    with open(CONFIG_FILE, "w") as f:
        json.dump({"ssid": ssid, "password": password}, f)

def connect_wifi(ssid, password):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.connect(ssid, password)
    for _ in range(20):
        if wlan.isconnected():
            print("WiFi OK:", wlan.ifconfig()[0])
            return wlan
        time.sleep(1)
    return None

def start_ap():
    ap = network.WLAN(network.AP_IF)
    ap.config(essid=AP_SSID, password=AP_PASS)
    ap.active(True)

    s = socket.socket()
    s.bind(("0.0.0.0", 80))
    s.listen(1)

    while True:
        conn, _ = s.accept()
        req = conn.recv(1024).decode()

        if "POST /save" in req:
            body = req.split("\r\n\r\n")[1]
            ssid = body.split("&")[0].split("=")[1].replace("+", " ")
            pwd  = body.split("&")[1].split("=")[1]
            save_wifi(ssid, pwd)
            conn.send("HTTP/1.1 200 OK\r\n\r\nSaved. Rebooting…")
            conn.close()
            time.sleep(2)
            machine.reset()
        else:
            conn.send("""HTTP/1.1 200 OK

<h3>PhytoNet WiFi Setup</h3>
<form method="POST" action="/save">
<input name="ssid"><br>
<input name="password" type="password"><br>
<button>Save</button>
</form>
""")
            conn.close()

# ================= SENSORS =================

# DHT11
dht_sensor = dht.DHT11(Pin(15))

# Analog Sensors
soil_adc  = ADC(26)   # Soil Moisture (ADC0)
light_adc = ADC(27)   # Light (ADC1)

# NPK UART Sensor
npk_uart = UART(1, baudrate=9600, tx=Pin(4), rx=Pin(5))

# ================= READ FUNCTIONS =================

def read_dht():
    try:
        dht_sensor.measure()
        return dht_sensor.temperature(), dht_sensor.humidity()
    except:
        return None, None

def read_soil():
    return int((soil_adc.read_u16() / 65535) * 100)

def read_light():
    return int((light_adc.read_u16() / 65535) * 100)

def read_npk():
    # MODBUS command for NPK sensor
    cmd = bytes([0x01,0x03,0x00,0x1E,0x00,0x03,0x65,0xCD])
    npk_uart.write(cmd)
    time.sleep(1)

    if npk_uart.any():
        data = npk_uart.read()
        try:
            n = data[3]
            p = data[5]
            k = data[7]
            return n, p, k
        except:
            pass
    return None, None, None

# ================= SEND DATA =================

def send_sensor_data():
    temp, hum = read_dht()

    payload = {
        "plant_id": PLANT_ID,
        "temperature_c": temp,
        "humidity_percent": hum,
        "soil_moisture": read_soil(),
        "light_intensity": read_light()
        # soil_ph REMOVED (manual/backend side)
    }

    try:
        requests.post(SENSOR_URL, json=payload, headers=HEADERS).close()
        print("Sensor sent:", payload)
    except:
        print("Sensor send failed")

def send_npk():
    n, p, k = read_npk()
    payload = {
        "plant_id": PLANT_ID,
        "nitrogen": n,
        "phosphorus": p,
        "potassium": k
    }

    try:
        requests.post(NPK_URL, json=payload, headers=HEADERS).close()
        print("NPK sent:", payload)
    except:
        print("NPK send failed")

def send_heartbeat(wlan):
    try:
        requests.post(
            HEARTBEAT_URL,
            json={"plant_id": PLANT_ID, "ip": wlan.ifconfig()[0]},
            headers=HEADERS
        ).close()
    except:
        pass

# ================= BOOT =================

cfg = load_wifi()
if cfg:
    wlan = connect_wifi(cfg["ssid"], cfg["password"])
    if not wlan:
        start_ap()
else:
    start_ap()

# ================= MAIN LOOP =================

last_sensor = 0
last_hb = 0

while True:
    now = time.time()

    if now - last_sensor > SENSOR_INTERVAL:
        last_sensor = now
        send_sensor_data()
        send_npk()

    if now - last_hb > HEARTBEAT_INTERVAL:
        last_hb = now
        send_heartbeat(network.WLAN(network.STA_IF))

    time.sleep(1)
