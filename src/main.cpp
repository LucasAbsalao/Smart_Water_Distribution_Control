#include <Arduino.h>
#include <WiFi.h>
#include "wifi_connection.h"
#include "experiment_led.h"


#define led_pin 22
#define port 3333

// put function declarations here:
int myFunction(int, int);

const char *ssid = "Pe-De-Panu";
const char *password = "quinhasNet";
WiFiServer server(port);

int count = 0;

void setup(){
	Serial.begin(9600);
	init_wifi(ssid, password, server);
}

void loop(){
	send_rssi_uptime(server, count);
	count++;
}


// put function definitions here:
int myFunction(int x, int y) {
  return x + y;
}