#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_system.h>
#include <esp_idf_version.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <time.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>








// EDIT THESE VALUES. Do not put the device credential in GitHub.
const char WIFI_SSID[] = "Mark Earlwin's A16";
const char WIFI_PASSWORD[] = "alorro123";
const char DEVICE_TOKEN[] = "021e85c333f82b184c8fa4ac71a4cb1d505e5799dd9cef3558eb8e0ace7ad775";
const char NODE1_UUID[] = "64c01080-6416-4a32-a9da-d024d22be68b";
const char NODE2_UUID[] = "88db0b2e-29eb-42f7-ab48-829fb0ca615e";








const char API_URL[] =
    "https://spams-tawny.vercel.app/api/device/telemetry";








// Trust roots for the HTTPS certificate chains used by Vercel.
// Keep certificate verification enabled.
const char HTTPS_ROOTS[] PROGMEM = R"CERT(
-----BEGIN CERTIFICATE-----
MIIFazCCA1OgAwIBAgIRAIIQz7DSQONZRGPgu2OCiwAwDQYJKoZIhvcNAQELBQAw
TzELMAkGA1UEBhMCVVMxKTAnBgNVBAoTIEludGVybmV0IFNlY3VyaXR5IFJlc2Vh
cmNoIEdyb3VwMRUwEwYDVQQDEwxJU1JHIFJvb3QgWDEwHhcNMTUwNjA0MTEwNDM4
WhcNMzUwNjA0MTEwNDM4WjBPMQswCQYDVQQGEwJVUzEpMCcGA1UEChMgSW50ZXJu
ZXQgU2VjdXJpdHkgUmVzZWFyY2ggR3JvdXAxFTATBgNVBAMTDElTUkcgUm9vdCBY
MTCCAiIwDQYJKoZIhvcNAQEBBQADggIPADCCAgoCggIBAK3oJHP0FDfzm54rVygc
h77ct984kIxuPOZXoHj3dcKi/vVqbvYATyjb3miGbESTtrFj/RQSa78f0uoxmyF+
0TM8ukj13Xnfs7j/EvEhmkvBioZxaUpmZmyPfjxwv60pIgbz5MDmgK7iS4+3mX6U
A5/TR5d8mUgjU+g4rk8Kb4Mu0UlXjIB0ttov0DiNewNwIRt18jA8+o+u3dpjq+sW
T8KOEUt+zwvo/7V3LvSye0rgTBIlDHCNAymg4VMk7BPZ7hm/ELNKjD+Jo2FR3qyH
B5T0Y3HsLuJvW5iB4YlcNHlsdu87kGJ55tukmi8mxdAQ4Q7e2RCOFvu396j3x+UC
B5iPNgiV5+I3lg02dZ77DnKxHZu8A/lJBdiB3QW0KtZB6awBdpUKD9jf1b0SHzUv
KBds0pjBqAlkd25HN7rOrFleaJ1/ctaJxQZBKT5ZPt0m9STJEadao0xAH0ahmbWn
OlFuhjuefXKnEgV4We0+UXgVCwOPjdAvBbI+e0ocS3MFEvzG6uBQE3xDk3SzynTn
jh8BCNAw1FtxNrQHusEwMFxIt4I7mKZ9YIqioymCzLq9gwQbooMDQaHWBfEbwrbw
qHyGO0aoSCqI3Haadr8faqU9GY/rOPNk3sgrDQoo//fb4hVC1CLQJ13hef4Y53CI
rU7m2Ys6xt0nUW7/vGT1M0NPAgMBAAGjQjBAMA4GA1UdDwEB/wQEAwIBBjAPBgNV
HRMBAf8EBTADAQH/MB0GA1UdDgQWBBR5tFnme7bl5AFzgAiIyBpY9umbbjANBgkq
hkiG9w0BAQsFAAOCAgEAVR9YqbyyqFDQDLHYGmkgJykIrGF1XIpu+ILlaS/V9lZL
ubhzEFnTIZd+50xx+7LSYK05qAvqFyFWhfFQDlnrzuBZ6brJFe+GnY+EgPbk6ZGQ
3BebYhtF8GaV0nxvwuo77x/Py9auJ/GpsMiu/X1+mvoiBOv/2X/qkSsisRcOj/KK
NFtY2PwByVS5uCbMiogziUwthDyC3+6WVwW6LLv3xLfHTjuCvjHIInNzktHCgKQ5
ORAzI4JMPJ+GslWYHb4phowim57iaztXOoJwTdwJx4nLCgdNbOhdjsnvzqvHu7Ur
TkXWStAmzOVyyghqpZXjFaH3pO3JLF+l+/+sKAIuvtd7u+Nxe5AW0wdeRlN8NwdC
jNPElpzVmbUq4JUagEiuTDkHzsxHpFKVK7q4+63SM1N95R1NbdWhscdCb+ZAJzVc
oyi3B43njTOQ5yOf+1CceWxG1bQVs5ZufpsMljq4Ui0/1lvh+wjChP4kqKOJ2qxq
4RgqsahDYVvTH9w7jXbyLeiNdd8XM2w9U/t7y0Ff/9yi0GE44Za4rF2LN9d11TPA
mRGunUHBcnWEvgJBQl9nJEiU0Zsnvgc/ubhPgXRR4Xq37Z0j4r7g1SgEEzwxA57d
emyPxgcYxn/eR44/KJ4EBs+lVDR3veyJm+kXQ99b21/+jh5Xos1AnX5iItreGCc=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIDjjCCAnagAwIBAgIQAzrx5qcRqaC7KGSxHQn65TANBgkqhkiG9w0BAQsFADBh
MQswCQYDVQQGEwJVUzEVMBMGA1UEChMMRGlnaUNlcnQgSW5jMRkwFwYDVQQLExB3
d3cuZGlnaWNlcnQuY29tMSAwHgYDVQQDExdEaWdpQ2VydCBHbG9iYWwgUm9vdCBH
MjAeFw0xMzA4MDExMjAwMDBaFw0zODAxMTUxMjAwMDBaMGExCzAJBgNVBAYTAlVT
MRUwEwYDVQQKEwxEaWdpQ2VydCBJbmMxGTAXBgNVBAsTEHd3dy5kaWdpY2VydC5j
b20xIDAeBgNVBAMTF0RpZ2lDZXJ0IEdsb2JhbCBSb290IEcyMIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEAuzfNNNx7a8myaJCtSnX/RrohCgiN9RlUyfuI
2/Ou8jqJkTx65qsGGmvPrC3oXgkkRLpimn7Wo6h+4FR1IAWsULecYxpsMNzaHxmx
1x7e/dfgy5SDN67sH0NO3Xss0r0upS/kqbitOtSZpLYl6ZtrAGCSYP9PIUkY92eQ
q2EGnI/yuum06ZIya7XzV+hdG82MHauVBJVJ8zUtluNJbd134/tJS7SsVQepj5Wz
tCO7TG1F8PapspUwtP1MVYwnSlcUfIKdzXOS0xZKBgyMUNGPHgm+F6HmIcr9g+UQ
vIOlCsRnKPZzFBQ9RnbDhxSJITRNrw9FDKZJobq7nMWxM4MphQIDAQABo0IwQDAP
BgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBhjAdBgNVHQ4EFgQUTiJUIBiV
5uNu5g/6+rkS7QYXjzkwDQYJKoZIhvcNAQELBQADggEBAGBnKJRvDkhj6zHd6mcY
1Yl9PMWLSn/pvtsrF9+wX3N3KjITOYFnQoQj8kVnNeyIv/iPsGEMNKSuIEyExtv4
NeF22d+mQrvHRAiGfzZ0JFrabA0UWTW98kndth/Jsw1HKj2ZL7tcu7XUIOGZX1NG
Fdtom/DzMNU+MeKNhJ7jitralj41E6Vf8PlwUHBHQRFXGU7Aj64GxJUTFy8bJZ91
8rGOmaFvE7FBcf6IKshPECBV1/MUReXgRPTqh5Uykw7+U0b6LJ3/iyK5S9kJRaTe
pLiaWN0bfVKfjllDiIGknibVb63dDcY3fe0Dkhvld1927jyNxF1WW6LZZm6zNTfl
MrY=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIFVzCCAz+gAwIBAgINAgPlk28xsBNJiGuiFzANBgkqhkiG9w0BAQwFADBHMQsw
CQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZpY2VzIExMQzEU
MBIGA1UEAxMLR1RTIFJvb3QgUjEwHhcNMTYwNjIyMDAwMDAwWhcNMzYwNjIyMDAw
MDAwWjBHMQswCQYDVQQGEwJVUzEiMCAGA1UEChMZR29vZ2xlIFRydXN0IFNlcnZp
Y2VzIExMQzEUMBIGA1UEAxMLR1RTIFJvb3QgUjEwggIiMA0GCSqGSIb3DQEBAQUA
A4ICDwAwggIKAoICAQC2EQKLHuOhd5s73L+UPreVp0A8of2C+X0yBoJx9vaMf/vo
27xqLpeXo4xL+Sv2sfnOhB2x+cWX3u+58qPpvBKJXqeqUqv4IyfLpLGcY9vXmX7w
Cl7raKb0xlpHDU0QM+NOsROjyBhsS+z8CZDfnWQpJSMHobTSPS5g4M/SCYe7zUjw
TcLCeoiKu7rPWRnWr4+wB7CeMfGCwcDfLqZtbBkOtdh+JhpFAz2weaSUKK0Pfybl
qAj+lug8aJRT7oM6iCsVlgmy4HqMLnXWnOunVmSPlk9orj2XwoSPwLxAwAtcvfaH
szVsrBhQf4TgTM2S0yDpM7xSma8ytSmzJSq0SPly4cpk9+aCEI3oncKKiPo4Zor8
Y/kB+Xj9e1x3+naH+uzfsQ55lVe0vSbv1gHR6xYKu44LtcXFilWr06zqkUspzBmk
MiVOKvFlRNACzqrOSbTqn3yDsEB750Orp2yjj32JgfpMpf/VjsPOS+C12LOORc92
wO1AK/1TD7Cn1TsNsYqiA94xrcx36m97PtbfkSIS5r762DL8EGMUUXLeXdYWk70p
aDPvOmbsB4om3xPXV2V4J95eSRQAogB/mqghtqmxlbCluQ0WEdrHbEg8QOB+DVrN
VjzRlwW5y0vtOUucxD/SVRNuJLDWcfr0wbrM7Rv1/oFB2ACYPTrIrnqYNxgFlQID
AQABo0IwQDAOBgNVHQ8BAf8EBAMCAYYwDwYDVR0TAQH/BAUwAwEB/zAdBgNVHQ4E
FgQU5K8rJnEaK0gnhS9SZizv8IkTcT4wDQYJKoZIhvcNAQEMBQADggIBAJ+qQibb
C5u+/x6Wki4+omVKapi6Ist9wTrYggoGxval3sBOh2Z5ofmmWJyq+bXmYOfg6LEe
QkEzCzc9zolwFcq1JKjPa7XSQCGYzyI0zzvFIoTgxQ6KfF2I5DUkzps+GlQebtuy
h6f88/qBVRRiClmpIgUxPoLW7ttXNLwzldMXG+gnoot7TiYaelpkttGsN/H9oPM4
7HLwEXWdyzRSjeZ2axfG34arJ45JK3VmgRAhpuo+9K4l/3wV3s6MJT/KYnAK9y8J
ZgfIPxz88NtFMN9iiMG1D53Dn0reWVlHxYciNuaCp+0KueIHoI17eko8cdLiA6Ef
MgfdG+RCzgwARWGAtQsgWSl4vflVy2PFPEz0tv/bal8xa5meLMFrUKTX5hgUvYU/
Z6tGn6D/Qqc6f1zLXbBwHSs09dR2CQzreExZBfMzQsNhFRAbd03OIozUhfJFfbdT
6u9AWpQKXCBfTkBdYiJ23//OYb2MI3jSNwLgjt7RETeJ9r/tSQdirpLsQBqvFAnZ
0E6yove+7u7Y/9waLd64NnHi/Hm3lCXRSHNboTXns5lndcEZOitHTtNCjv0xyBZm
2tIMPNuzjsmhDYAPexZ3FL//2wmUspO8IFgV6dtxQ/PeEMMA3KgqlbbC1j+Qa3bb
bP6MvPJwNQzcmRk13NfIRmPVNnGuV/u3gm3c
-----END CERTIFICATE-----
)CERT";








constexpr uint32_t MAGIC = 0x5350414D;  // 'SPAM'
constexpr uint8_t PROTOCOL_VERSION = 2;
constexpr uint32_t UPLOAD_INTERVAL_MS = 30000;
constexpr uint32_t MAX_NODE_AGE_MS = 120000;
constexpr uint8_t VALID_TEMP = 0x01;
constexpr uint8_t VALID_TDS = 0x02;
constexpr uint8_t VALID_PH = 0x04;
constexpr uint8_t VALID_TURBIDITY = 0x08;
constexpr uint8_t VALID_WATER_RAW = 0x10;
constexpr uint8_t VALID_VIBRATION = 0x20;








struct __attribute__((packed)) SensorPacket {
  uint32_t magic;
  uint8_t version, slot, validMask, vibrationDetected;
  uint32_t sequence;
  char bootId[37];
  float temperatureC, tdsPpm, ph, turbidityVoltage;
  uint16_t waterLevelRaw;
  uint16_t vibrationRaw;
  uint32_t checksum;
};


struct RxPacket {
  SensorPacket sample;
  uint32_t arrivalMs;
  time_t receivedEpoch;
};
struct NodeCache {
  bool present = false;
  RxPacket rx{};
  bool unpublished = false;
};
QueueHandle_t rxQueue;
NodeCache cache[2];
char gatewayBootId[37];
uint32_t gatewaySeq = 0;
uint32_t previousUpload = 0;
String pendingJson;
uint32_t pendingNodeSeq[2] = {0, 0};
char pendingNodeBoot[2][37] = {{0}, {0}};
bool pendingNodeIncluded[2] = {false, false};








uint32_t checksum32(const SensorPacket &p) {
  const uint8_t *b = reinterpret_cast<const uint8_t *>(&p);
  uint32_t hash = 2166136261u;
  for (size_t i = 0; i < sizeof(p) - sizeof(p.checksum); ++i)
    hash = (hash ^ b[i]) * 16777619u;
  return hash;
}








void makeUuid(char out[37]) {
  uint8_t b[16];
  for (int i = 0; i < 16; i += 4) {
    uint32_t r = esp_random();
    memcpy(b + i, &r, 4);
  }
  b[6] = (b[6] & 0x0F) | 0x40;  // Version 4.
  b[8] = (b[8] & 0x3F) | 0x80;  // RFC variant.
  snprintf(out, 37,
           "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-"
           "%02x%02x%02x%02x%02x%02x",
           b[0],b[1],b[2],b[3],b[4],b[5],b[6],b[7],
           b[8],b[9],b[10],b[11],b[12],b[13],b[14],b[15]);
}








String utcIso(time_t stamp) {
  struct tm t;
  gmtime_r(&stamp, &t);
  char buf[25];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &t);
  return String(buf);
}








void handleEspNowReceive(const uint8_t *data, int len) {
  if (len != sizeof(SensorPacket) || !data) return;
  RxPacket item{};
  memcpy(&item.sample, data, sizeof(SensorPacket));
  const SensorPacket &p = item.sample;
  if (p.magic != MAGIC || p.version != PROTOCOL_VERSION ||
      p.slot < 1 || p.slot > 2 || p.bootId[36] != '\0' ||
      p.checksum != checksum32(p)) return;
  item.arrivalMs = millis();
  item.receivedEpoch = time(nullptr); // Gateway receive time, NOT node sample time.
  xQueueSend(rxQueue, &item, 0); // No HTTP or Serial inside Wi-Fi callback.
}

#if ESP_IDF_VERSION_MAJOR >= 5
void onEspNowReceive(const esp_now_recv_info_t *info,
                     const uint8_t *data, int len) {
  if (!info) return;
  handleEspNowReceive(data, len);
}
#else
void onEspNowReceive(const uint8_t *macAddress,
                     const uint8_t *data, int len) {
  if (!macAddress) return;
  handleEspNowReceive(data, len);
}
#endif










void drainReceiveQueue() {
  RxPacket item;


  while (xQueueReceive(rxQueue, &item, 0) == pdTRUE) {


    NodeCache &c = cache[item.sample.slot - 1];


    const bool sameBoot = c.present &&
      strcmp(c.rx.sample.bootId, item.sample.bootId) == 0;


    if (sameBoot &&
        item.sample.sequence <= c.rx.sample.sequence) {
      continue;
    }


    c.rx = item;
    c.present = true;
    c.unpublished = true;


    const SensorPacket &p = item.sample;


    Serial.printf(
      "NODE %u seq=%lu temp=%.2fC TDS=%.1fppm "
      "pH=%.2f turbidity=%.2fV levelRAW=%u mask=0x%02X\n",
      p.slot,
      (unsigned long)p.sequence,
      p.temperatureC,
      p.tdsPpm,
      p.ph,
      p.turbidityVoltage,
      p.waterLevelRaw,
      p.validMask
    );


    // Piezo vibration information
    Serial.printf(
      "NODE %u vibration=%u detected=%u mask=0x%02X\n",
      p.slot,
      p.vibrationRaw,
      p.vibrationDetected,
      p.validMask
    );
  }
}










String buildPacket() {
  time_t now = time(nullptr);
  if (now < 1700000000) return String(); // Wait for valid NTP clock.
  String body;
  body.reserve(1100);
  body += "{\"gateway\":{\"boot_id\":\"";
  body += gatewayBootId;
  body += "\",\"sequence\":";
  body += String(gatewaySeq++);
  body += ",\"sampled_at\":\"";
  body += utcIso(now);
  body += "\",\"battery_percent\":null,\"voltage\":null,";
  body += "\"charging\":null,\"solar_watts\":null,";
  body += "\"solar_voltage\":null,\"pump_state\":\"unknown\"},\"nodes\":[";
  bool first = true;
  for (int i = 0; i < 2; ++i) pendingNodeIncluded[i] = false;
  for (int i = 0; i < 2; ++i) {
    NodeCache &c = cache[i];
    if (!c.present || !c.unpublished ||
        millis() - c.rx.arrivalMs > MAX_NODE_AGE_MS) continue;
    const SensorPacket &p = c.rx.sample;
    pendingNodeIncluded[i] = true;
    pendingNodeSeq[i] = p.sequence;
    memcpy(pendingNodeBoot[i], p.bootId, sizeof(p.bootId));
    if (!first) body += ',';
    first = false;
    body += "{\"node_id\":\"";
    body += (i == 0 ? NODE1_UUID : NODE2_UUID);
    body += "\",\"boot_id\":\"";
    body += p.bootId;
    body += "\",\"sequence\":";
    body += String(p.sequence);
    body += ",\"sampled_at\":\"";
    // ESP-NOW nodes have no synchronized clock. Use gateway receive time.
    time_t when = c.rx.receivedEpoch >= 1700000000 ?
                  c.rx.receivedEpoch : now;
    body += utcIso(when);
    body += "\",\"temperature_c\":";
    if (p.validMask & VALID_TEMP) body += String(p.temperatureC, 2);
    else body += "null";
    body += ",\"water_level_m\":null,\"battery_percent\":null";
    body += ",\"tds_ppm\":";
    if (p.validMask & VALID_TDS) body += String(p.tdsPpm, 2);
    else body += "null";
    body += ",\"ph_value\":";
    if (p.validMask & VALID_PH) body += String(p.ph, 2);
    else body += "null";
    body += ",\"turbidity_voltage\":";
    if (p.validMask & VALID_TURBIDITY)
      body += String(p.turbidityVoltage, 3);
    else body += "null";
    body += ",\"turbidity_ntu\":null,\"water_level_raw\":";
    if (p.validMask & VALID_WATER_RAW) body += String(p.waterLevelRaw);
    else body += "null";
    const bool temperatureValid = p.validMask & VALID_TEMP;
    const bool rawLevelValid = p.validMask & VALID_WATER_RAW;

    body += ",\"piezo_raw\":";
    if (p.validMask & VALID_VIBRATION) {
      body += String(p.vibrationRaw);
    } else {
      body += "null";
    }

    body += ",\"piezo_detected\":";
    if (p.validMask & VALID_VIBRATION) {
      body += p.vibrationDetected ? "true" : "false";
    } else {
      body += "null";
    }

    body += ",\"sensor_health\":\"";
    body += temperatureValid
                ? (rawLevelValid ? "healthy" : "degraded")
                : "failed";
    body += "\"}";
  }
  body += "]}";
  return body;
}








bool submitPending() {
  if (pendingJson.isEmpty()) return false;
  Serial.printf("Gateway UTC: %s\n", utcIso(time(nullptr)).c_str());
  if (WiFi.status() != WL_CONNECTED) {
    Serial.printf("HTTPS skipped: Wi-Fi disconnected (status %d)\n",
                  WiFi.status());
    return false;
  }
  IPAddress serverIp;
  if (!WiFi.hostByName("spams-tawny.vercel.app", serverIp)) {
    Serial.println("HTTPS DNS lookup failed for spams-tawny.vercel.app");
    return false;
  }
  Serial.printf("HTTPS target resolved to %s\n", serverIp.toString().c_str());
  WiFiClientSecure tls;
  tls.setCACert(HTTPS_ROOTS); // Never use setInsecure().
  HTTPClient http;
  http.setTimeout(12000);
  if (!http.begin(tls, API_URL)) {
    Serial.println("HTTPS setup failed before request.");
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", String("Bearer ") + DEVICE_TOKEN);
  const int status = http.POST(pendingJson);
  if (status <= 0) {
    char tlsError[256] = {};
    const int tlsErrorCode = tls.lastError(tlsError, sizeof(tlsError));
    Serial.printf("HTTPS transport error %d (%s); TLS detail %d: %s\n",
                  status, HTTPClient::errorToString(status).c_str(),
                  tlsErrorCode, tlsError);
  }
  const String reply = http.getString();
  http.end();
  Serial.printf("Cloud HTTP %d: %s\n", status, reply.c_str());
  if (status != 200 && status != 201) return false;
  pendingJson = "";
  for (int i = 0; i < 2; ++i) {
    if (pendingNodeIncluded[i] && cache[i].present &&
        cache[i].rx.sample.sequence == pendingNodeSeq[i] &&
        strcmp(cache[i].rx.sample.bootId, pendingNodeBoot[i]) == 0)
      cache[i].unpublished = false;
  }
  return true;
}








void setup() {
  Serial.begin(115200);
  delay(500);
  rxQueue = xQueueCreate(16, sizeof(RxPacket));
  if (!rxQueue) { Serial.println("Queue allocation failed"); abort(); }
  makeUuid(gatewayBootId);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print('.'); }
  Serial.println();
  Serial.printf("Gateway MAC: %s, Wi-Fi channel: %d\n",
                WiFi.macAddress().c_str(), WiFi.channel());
  Serial.printf("Gateway protocol version: %u\n", PROTOCOL_VERSION);
  Serial.print("Gateway IP: ");
  Serial.println(WiFi.localIP());
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  if (esp_now_init() != ESP_OK) { Serial.println("ESP-NOW failed"); abort(); }
  esp_now_register_recv_cb(onEspNowReceive);
  Serial.println("SPAMS gateway ready. Use router 2.4 GHz channel 1-11.");
}








void loop() {
  drainReceiveQueue();
  if (WiFi.status() != WL_CONNECTED) {
    static uint32_t lastRetry = 0;
    if (millis() - lastRetry > 5000) {
      lastRetry = millis();
      WiFi.reconnect();
    }
  }
  if (millis() - previousUpload < UPLOAD_INTERVAL_MS) {
    delay(25); return;
  }
  previousUpload = millis();
  if (pendingJson.isEmpty()) pendingJson = buildPacket();
  if (!pendingJson.isEmpty() && !submitPending())
    Serial.println("Upload pending; will retry identical packet next interval.");
}







