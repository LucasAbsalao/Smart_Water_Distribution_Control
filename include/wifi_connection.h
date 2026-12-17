
#pragma once
#include<WiFi.h>
#include<stddef.h>

void init_wifi(const char *ssid, const char *password, WiFiServer &server);
void init_wifi_ap(const char *ssid, const char *password, WiFiServer &server);
void send_rssi_uptime(WiFiServer &server, int count);
bool communicate(WiFiClient &client, uint8_t *data, uint8_t *receive_data, size_t data_size);
bool connect_client(WiFiClient &client, WiFiServer &server);
bool connect_client_ap(WiFiClient &client, WiFiServer &server);
size_t send_payload(WiFiClient &client, uint8_t *data, size_t data_size);