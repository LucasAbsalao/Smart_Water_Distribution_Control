#include<Arduino.h>
#include"experiment_led.h"

void setup_led(int led_pin){
    pinMode(led_pin, OUTPUT);
}

void loop_led(int led_pin, bool serial_init){
    digitalWrite(led_pin, HIGH);
	delay(5000);

    if(serial_init){
        Serial.println("Turn off LED\n");
    }
    
	digitalWrite(led_pin, LOW);
	delay(1000);
}