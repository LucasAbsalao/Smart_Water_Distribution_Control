
#pragma once
#include<WiFi.h>
#include<stddef.h>

void init_wifi(const char *ssid, const char *password, WiFiServer &server);
void send_rssi_uptime(WiFiServer &server, int count);
void communicate(WiFiClient &client, uint8_t *data, size_t data_size);
bool connect_client(WiFiClient &client, WiFiServer &server);
size_t send_payload(WiFiClient &client, uint8_t *data, size_t data_size);