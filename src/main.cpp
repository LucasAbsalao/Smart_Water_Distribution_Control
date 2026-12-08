#include <Arduino.h>
#include "wifi_connection.h"
#include "data.h"
#include "secrets.h" // Used for storing WiFi's ssid and password

// Don't use pins 0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, , 14(avoid), 15
// Only inputs 34, 35, 36, 39

#define TRIGGER 18
#define ECHO 19
#define BUTTON 4


#define port 3333

WiFiServer server(port);
WiFiClient client;

int count = 0;
bool is_client_connected = 0;

Data devices_data;

uint8_t *send_buffer;

void setup(){
	Serial.begin(9600);

	pinMode(ECHO, INPUT);
	pinMode(TRIGGER, OUTPUT);
	pinMode(BUTTON, INPUT);

	delay(2000);

	init_wifi(ssid, password, server);

	send_buffer = devices_data.get_buffer_8bits();
	
}

void loop(){

	if(!client.connected())
		is_client_connected = connect_client(client, server);

	Serial.print("Count: ");
	Serial.println(count++);


	uint32_t button_state = digitalRead(BUTTON);

	
	delay(50);
	
	// devices_data.flux_main = (uint32_t) duracao; // I know that this can cause an overflow, but the real sensor has just 32 bits int range. Ultrasonic is just being tested 
	devices_data.water_pump = (uint32_t) button_state;
	
	devices_data.update_buffer();
	communicate(client, send_buffer, devices_data.get_buffer_size());

	count++;
}
