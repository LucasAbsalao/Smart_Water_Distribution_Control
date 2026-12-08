
#include <Arduino.h>

const int PINO_SENSOR = 4;

// Lógica: true = LOW significa líquido | false = HIGH significa líquido
const bool SENSOR_ATIVO_EM_NIVEL_BAIXO = false;

// Configuração do pino: INPUT, INPUT_PULLUP ou INPUT_PULLDOWN
const int MODO_PINO = INPUT;

bool estadoLiquido = false;
bool estadoCandidato = false;
uint8_t contagemIgual = 0;
const uint8_t LEITURAS_CONFIRMACAO = 3;

unsigned long ultimoTempoLeitura = 0;
const unsigned long INTERVALO_LEITURA_MS = 200;

bool lerLiquidoDetectado() {
  int leitura = digitalRead(PINO_SENSOR);
  return SENSOR_ATIVO_EM_NIVEL_BAIXO ? (leitura == LOW) : (leitura == HIGH);
}

void setup() {
  Serial.begin(115200);

  // NPN com pull-up externo de 10k: INPUT. Sem ele: INPUT_PULLUP.
  // Y25-V / PNP com divisor: INPUT.
  pinMode(PINO_SENSOR, MODO_PINO);

  estadoLiquido = lerLiquidoDetectado();
  estadoCandidato = estadoLiquido;
  Serial.println("Monitor XKC-Y25 iniciado...");
  Serial.println(estadoLiquido ? "Status: LIQUIDO DETECTADO" : "Status: SEM LIQUIDO");
}

void loop() {
  if (millis() - ultimoTempoLeitura >= INTERVALO_LEITURA_MS) {
    ultimoTempoLeitura = millis();

    bool leitura = lerLiquidoDetectado();
    if (leitura == estadoCandidato) {
      if (contagemIgual < LEITURAS_CONFIRMACAO) contagemIgual++;
    } else {
      estadoCandidato = leitura;
      contagemIgual = 1;
    }

    if (contagemIgual >= LEITURAS_CONFIRMACAO && estadoCandidato != estadoLiquido) {
      estadoLiquido = estadoCandidato;
      Serial.println(estadoLiquido ? "Status: LIQUIDO DETECTADO" : "Status: SEM LIQUIDO");
    }
  }
}