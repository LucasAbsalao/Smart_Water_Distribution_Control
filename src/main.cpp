#include <Arduino.h>

// put function declarations here:
int myFunction(int, int);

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

#define led_pin 22

void setup(){
	Serial.begin(9600);
	setup_led(led_pin);
}

void loop(){
	loop_led(led_pin, true);
}


// put function definitions here:
int myFunction(int x, int y) {
  return x + y;
}