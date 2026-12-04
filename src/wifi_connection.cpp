#include<Arduino.h>
#include<WiFi.h>
#include"wifi_connection.h"


void init_wifi(const char *ssid, const char *password, WiFiServer &server){
    Serial.print("Conectando-se a ");
    Serial.println(ssid);

    WiFi.mode(WIFI_STA);

    WiFi.begin(ssid, password);

    while(WiFi.status() != WL_CONNECTED){
        delay(500);
        Serial.print(".");
    }

    Serial.println("\nWiFI conectado.");
    Serial.print("Endereço IP: ");
    Serial.println(WiFi.localIP());

    server.begin();
}

void send_rssi_uptime(WiFiServer &server, int count){
    WiFiClient client = server.accept(); // verifica se tem um cliente conectado ao servidor da esp
    
    if(!client){
        Serial.printf("No Clients appeared %d\n", count);
        return;
    }

    client.println("RSSI, Uptime");
    while(client.connected()){
        client.printf("%d,%lu\n", WiFi.RSSI(), millis()/1000);
        delay(100);
    }
}

bool connect_client(WiFiClient &client, WiFiServer &server){
    client = server.accept();

    if(!client){
        Serial.printf("No Clients appeared in ");
        Serial.println(WiFi.localIP());
        return false;
    }

    Serial.println("A client connected! IP: " + client.remoteIP().toString());

    return true;

}

void communicate(WiFiClient &client, uint8_t *data, size_t data_size){
    if(client.connected()){
        size_t sent_bytes = send_payload(client, data, data_size);
    }

}

size_t send_payload(WiFiClient &client, uint8_t *data, size_t data_size){
    if(!client){
        return 0;
    }

    size_t sent_bytes = client.write(data, data_size);

    return sent_bytes;
}