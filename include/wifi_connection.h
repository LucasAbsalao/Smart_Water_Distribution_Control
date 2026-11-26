#include<WiFi.h>

void init_wifi(const char *ssid, const char *password, WiFiServer server);
void send_rssi_uptime(WiFiServer server, int count);