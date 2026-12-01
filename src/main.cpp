#include <Arduino.h>
#include <WiFi.h>
#include "wifi_connection.h"
#include "experiment_led.h"

// Don't use pins 0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 15
// Only inputs 34, 35, 36, 39


#define warter_pump 4 // Change to 33 if something goes wrong

#define valve_1 16
#define valve_2 17
#define valve_3 18
#define valve_4 19

#define flux_main 20
#define flux_1 21
#define flux_2 22
#define flux_3 23
#define flux_4 24

#define level_1 25
#define level_2 26
#define level_3 27
#define level_4 32


#define port 3333

// put function declarations here:
int myFunction(int, int);

const char *ssid = "";
const char *password = "";
WiFiServer server(port);

int count = 0;

void setup(){
	Serial.begin(9600);

	pinMode(warter_pump, OUTPUT);

	pinMode(valve_1, OUTPUT);
	pinMode(valve_2, OUTPUT);
	pinMode(valve_3, OUTPUT);
	pinMode(valve_4, OUTPUT);

	pinMode(flux_main, INPUT);
	pinMode(flux_1, INPUT);
	pinMode(flux_2, INPUT);
	pinMode(flux_3, INPUT);
	pinMode(flux_4, INPUT);

	pinMode(level_1, INPUT);
	pinMode(level_2, INPUT);
	pinMode(level_3, INPUT);
	pinMode(level_4, INPUT);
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