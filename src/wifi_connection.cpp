#include<Arduino.h>
#include<WiFi.h>


void init_wifi(const char *ssid, const char *password, WiFiServer server){
    Serial.print("Conectando-se a ");
    Serial.println(ssid);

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

void send_rssi_uptime(WiFiServer server, int count){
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

size_t send_payload(WiFiClient client, uint8_t *data, size_t data_size){
    if(!client){
        return;
    }

    size_t sent_bytes = 0;
    while(client.connected()){
        sent_bytes = client.write(data, data_size);
    }

    return sent_bytes;
}