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

void init_wifi_ap(const char *ssid, const char *password, WiFiServer &server){
    Serial.println("Iniciando Ponto de Acesso...");
    WiFi.mode(WIFI_AP);

    WiFi.softAP(ssid, password);

    IPAddress IP = WiFi.softAPIP();
    Serial.println("AP IP address: ");
    Serial.println(IP);
    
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

bool connect_client_ap(WiFiClient &client, WiFiServer &server){
    client = server.accept();

    if(!client){
        Serial.printf("No Clients appeared in ");
        Serial.println(WiFi.softAPIP());
        return false;
    }

    Serial.println("A client connected! IP: " + client.remoteIP().toString());

    return true;
}

bool communicate(WiFiClient &client, uint8_t *data, uint8_t *receive_data, size_t data_size){
    bool received = false;
    if(client.connected()){
        send_payload(client, data, data_size);
        
        while(client.available() >= static_cast<int>(data_size)){
            size_t bytes_read = client.readBytes(receive_data, data_size);
            if(bytes_read == data_size){
                received = true;
            }
        }
    }
    return received;
}

size_t send_payload(WiFiClient &client, uint8_t *data, size_t data_size){
    if(!client){
        return 0;
    }

    size_t sent_bytes = client.write(data, data_size);

    return sent_bytes;
}