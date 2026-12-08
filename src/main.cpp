#include <Arduino.h>
#include "wifi_connection.h"
#include "data.h"
#include "secrets.h" // Used for storing WiFi's ssid and password

// Don't use pins 0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, , 14(avoid), 15, 20 (doesn't exist), 24(doesn't exist)
// Only inputs 34, 35, 36, 39

#define WATER_PUMP 4 // Change to 33 if something goes wrong

#define VALVE_1 16 //RX2
#define VALVE_2 17 //TX2
#define VALVE_3 18
#define VALVE_4 19

#define FLUX_MAIN 33
#define FLUX_1 34
#define FLUX_2 35
#define FLUX_3 36
#define FLUX_4 39

#define LEVEL_MAIN 21
#define LEVEL_1 25
#define LEVEL_2 26
#define LEVEL_3 27
#define LEVEL_4 32

// #define TRIGGER 18
// #define ECHO 19
// #define BUTTON 21


#define port 3333

WiFiServer server(port);
WiFiClient client;

int count = 0;
bool is_client_connected = 0;

Data devices_data;

uint8_t *send_buffer;

void setup(){
	Serial.begin(115200);

	pinMode(WATER_PUMP, OUTPUT);

	pinMode(VALVE_1, OUTPUT);
	pinMode(VALVE_2, OUTPUT);
	pinMode(VALVE_3, OUTPUT);
	pinMode(VALVE_4, OUTPUT);

	pinMode(FLUX_MAIN, INPUT);
	pinMode(FLUX_1, INPUT);
	pinMode(FLUX_2, INPUT);
	pinMode(FLUX_3, INPUT);
	pinMode(FLUX_4, INPUT);

	pinMode(LEVEL_1, INPUT);
	pinMode(LEVEL_2, INPUT);
	pinMode(LEVEL_3, INPUT);
	pinMode(LEVEL_4, INPUT);

	// pinMode(ECHO, INPUT);
	// pinMode(TRIGGER, OUTPUT);
	// pinMode(BUTTON, INPUT);

	init_wifi(ssid, password, server);

	send_buffer = devices_data.get_buffer_8bits();
	
}

void loop(){

	if(!client.connected())
		is_client_connected = connect_client(client, server);

	Serial.print("Count: ");
	Serial.println(count++);

	// unsigned long duracao = 0;
	// float distancia = 0;

	// digitalWrite(TRIGGER, LOW);
	// delayMicroseconds(2);
	// digitalWrite(TRIGGER, HIGH);
	// delayMicroseconds(10);
	// digitalWrite(TRIGGER, LOW);

	// duracao = pulseIn(ECHO, HIGH, 200000);
	// distancia = duracao * 0.034 / 2;

	// Serial.print("Distancia: ");
	// Serial.print(distancia);
	// Serial.println(" cm");

	// uint32_t button_state = digitalRead(BUTTON);

	// Serial.printf("Botão: %lu\n", button_state);
	// if(button_state){
	// 	Serial.println("Botao apertado");
	// }
	// else {
	// 	Serial.println("Botao solto");
	// }
	// Serial.println("---------------------");
	// delay(200);

	
	// devices_data.flux_main = (uint32_t) duracao; // I know that this can cause an overflow, but the real sensor has just 32 bits int range. Ultrasonic is just being tested 
	// devices_data.flux_1 = (uint32_t) button_state;
	
	devices_data.update_buffer();
	communicate(client, send_buffer, devices_data.get_buffer_size());
	// send_rssi_uptime(server, count);
	// count++;
}
