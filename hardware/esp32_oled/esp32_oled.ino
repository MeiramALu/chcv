// МнемоСурет — физикалық интерфейс: ESP32 + OLED 128x64 (SSD1306, I2C)
// Соңғы құрастырылған сөйлемді /api/device/latest/ арқылы алып, OLED-ке шығарады.
// Түйме (GPIO 0, BOOT) — мәтінді қолмен жаңарту. Жарықдиод (GPIO 2) — жаңа сурет келгенде жанады.
// Кітапханалар: Adafruit SSD1306, Adafruit GFX, ArduinoJson (Library Manager).
// Сымдар: SDA→GPIO21, SCL→GPIO22, VCC→3V3, GND→GND.
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

const char* WIFI_SSID = "WIFI_NAME";
const char* WIFI_PASS = "WIFI_PASSWORD";
// Компьютердің LAN IP-і (Django: python manage.py runserver 0.0.0.0:8000, ALLOWED_HOSTS-қа IP қосыңыз)
const char* URL = "http://192.168.1.50:8000/api/device/latest/";  // + "?key=DEVICE_TOKEN" егер .env-те берілсе

const int BTN = 0, LED = 2;
const unsigned long POLL_MS = 5000;

Adafruit_SSD1306 oled(128, 64, &Wire, -1);
int lastId = -1;
unsigned long lastPoll = 0;

void show(const char* title, JsonArray lines) {
  oled.clearDisplay();
  oled.setTextSize(1);
  oled.setTextColor(SSD1306_WHITE);
  oled.setCursor(0, 0);
  oled.println(title);
  oled.drawLine(0, 9, 127, 9, SSD1306_WHITE);
  int y = 12;
  for (JsonVariant l : lines) {
    oled.setCursor(0, y);
    oled.println(l.as<const char*>());
    y += 9;
    if (y > 56) break;
  }
  oled.display();
}

void poll() {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  http.begin(URL);
  http.setTimeout(4000);
  if (http.GET() == 200) {
    StaticJsonDocument<1024> doc;
    if (!deserializeJson(doc, http.getString())) {
      int id = doc["id"] | 0;
      char title[32];
      snprintf(title, sizeof(title), "MnemoSuret  *%d", (int)(doc["stars"] | 0));
      show(title, doc["lines"].as<JsonArray>());
      if (id != lastId) {            // жаңа сурет — жарықдиод 1 секунд жанады
        lastId = id;
        digitalWrite(LED, HIGH); delay(1000); digitalWrite(LED, LOW);
      }
    }
  }
  http.end();
}

void setup() {
  pinMode(BTN, INPUT_PULLUP);
  pinMode(LED, OUTPUT);
  Wire.begin(21, 22);
  oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  oled.clearDisplay(); oled.setCursor(0, 0); oled.println("WiFi..."); oled.display();
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(300);
  poll();
}

void loop() {
  if (millis() - lastPoll > POLL_MS || digitalRead(BTN) == LOW) {
    lastPoll = millis();
    poll();
    delay(200);   // түймені басқандағы дірілден қорғау
  }
}
