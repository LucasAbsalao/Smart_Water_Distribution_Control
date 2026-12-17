#include <Arduino.h>
#include "wifi_connection.h"
#include "data.h"
#include "secrets.h" // Used for storing WiFi's ssid and password
#include "sensors.h"

// Don't use pins 0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, , 14(avoid), 15, 20 (doesn't exist), 24(doesn't exist)
// Only inputs 34, 35, 36, 39

#define WATER_PUMP 4 // Change to 33 if something goes wrong

#define VALVE_1 19 //RX2
#define VALVE_2 18 //TX2
#define VALVE_3 17
#define VALVE_4 16

#define FLUX_MAIN 32
#define FLUX_1 26
#define FLUX_2 25
#define FLUX_3 21
#define FLUX_4 27

#define LEVEL_MAIN 33
#define LEVEL_1 36
#define LEVEL_2 39
#define LEVEL_3 34
#define LEVEL_4 35

#define port 3333

WiFiServer server(port);
WiFiClient client;

int count = 0;
bool is_client_connected = 0;


// Lógica: true = LOW significa líquido | false = HIGH significa líquido
const bool SENSOR_ATIVO_EM_NIVEL_BAIXO = false;
const int limiteConfirmacaoNivel = 3;

volatile uint32_t flowPulseCount1;
volatile uint32_t flowPulseCount2;
volatile uint32_t flowPulseCount3;
volatile uint32_t flowPulseCount4;
volatile uint32_t flowPulseCountMain;

void IRAM_ATTR onFlowPulseHandler1() {
  flowPulseCount1 = flowPulseCount1 + 1;
}
void IRAM_ATTR onFlowPulseHandler2() {
  flowPulseCount2 = flowPulseCount2 + 1;
}
void IRAM_ATTR onFlowPulseHandler3() {
  flowPulseCount3 = flowPulseCount3 + 1;
}
void IRAM_ATTR onFlowPulseHandler4() {
  flowPulseCount4 = flowPulseCount4 + 1;
}
void IRAM_ATTR onFlowPulseHandlerMain() {
  flowPulseCountMain = flowPulseCountMain + 1;
}

Flux fluxMain(FLUX_MAIN, flowPulseCountMain, onFlowPulseHandlerMain);
Flux flux1(FLUX_1, flowPulseCount1, onFlowPulseHandler1);
Flux flux2(FLUX_2, flowPulseCount2, onFlowPulseHandler2);
Flux flux3(FLUX_3, flowPulseCount3, onFlowPulseHandler3);
Flux flux4(FLUX_4, flowPulseCount4, onFlowPulseHandler4);

Level levelMain(LEVEL_MAIN, SENSOR_ATIVO_EM_NIVEL_BAIXO, limiteConfirmacaoNivel);
Level level1(LEVEL_1, SENSOR_ATIVO_EM_NIVEL_BAIXO, limiteConfirmacaoNivel);
Level level2(LEVEL_2, SENSOR_ATIVO_EM_NIVEL_BAIXO, limiteConfirmacaoNivel);
Level level3(LEVEL_3, SENSOR_ATIVO_EM_NIVEL_BAIXO, limiteConfirmacaoNivel);
Level level4(LEVEL_4, SENSOR_ATIVO_EM_NIVEL_BAIXO, limiteConfirmacaoNivel);

Data devices_data;
uint8_t *send_buffer;
uint32_t receive_buffer[static_cast<int>(Devices::Count)] = {0};
uint32_t tempo=0;
const uint32_t delay_loop = 500;

const bool access_point = true;

void setup(){
	Serial.begin(115200);
	delay(500);

	pinMode(WATER_PUMP, OUTPUT);

	pinMode(VALVE_1, OUTPUT);
	pinMode(VALVE_2, OUTPUT);
	pinMode(VALVE_3, OUTPUT);
	pinMode(VALVE_4, OUTPUT);

	fluxMain.setup();
	flux1.setup();
	flux2.setup();
	flux3.setup();
	flux4.setup();

	levelMain.setup();
	level1.setup();
	level2.setup();
	level3.setup();
	level4.setup();

	if (access_point){
		init_wifi_ap(ssid_ap, password_ap, server);
	}
	else{
		init_wifi(ssid, password, server);
	}

	send_buffer = devices_data.get_buffer_8bits();

	while(!client.connected()){
		delay(500);
		if(access_point){
			is_client_connected = connect_client_ap(client, server);
		}
		else{
			is_client_connected = connect_client(client, server);
		}
	}
	//Mock
	pinMode(WATER_PUMP, OUTPUT);

	pinMode(VALVE_1, OUTPUT);
	pinMode(VALVE_2, OUTPUT);
	pinMode(VALVE_3, OUTPUT);
	pinMode(VALVE_4, OUTPUT);

}

void loop(){	
	if(millis() - tempo < delay_loop){
		return;
	}

	tempo = millis();

	// Serial.print("Count: ");
	// Serial.println(count++);

	devices_data.flux_main = fluxMain.read();
	devices_data.flux_1 = flux1.read();
	devices_data.flux_2 = flux2.read();
	devices_data.flux_3 = flux3.read();
	devices_data.flux_4 = flux4.read();

	devices_data.level_main = levelMain.read();
	devices_data.level_1 = level1.read();
	devices_data.level_2 = level2.read();
	devices_data.level_3 = level3.read();
	devices_data.level_4 = level4.read();
	
	devices_data.update_buffer();
	if(communicate(client, send_buffer, (uint8_t *) receive_buffer, devices_data.get_buffer_size())){
		devices_data.update_after_received(receive_buffer);
	}

	analogWrite(WATER_PUMP, devices_data.water_pump);

	digitalWrite(VALVE_1, devices_data.valve_1);
	digitalWrite(VALVE_2, devices_data.valve_2);
	digitalWrite(VALVE_3, devices_data.valve_3);
	digitalWrite(VALVE_4, devices_data.valve_4);
}
