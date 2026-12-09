
#include"sensors.h"

Flux::Flux(const int flux_pin, 
           volatile uint32_t &flowPulseCountVariable, 
           void (*func)()): previousFlowSample({0,0}),
                          flowPulseCount(flowPulseCountVariable),
                          isr(func),
                          pin(flux_pin)
{}

FlowSnapshot Flux::takeFlowSnapshot() {
  FlowSnapshot sample;
  noInterrupts();
  sample.timeMs = millis();
  sample.pulses = this->flowPulseCount;
  interrupts();
  return sample;
}

void Flux::setupFlowSensor() {

  pinMode(this->pin, INPUT);
  attachInterrupt(digitalPinToInterrupt(this->pin), this->isr, FALLING);

  Serial.printf("FLOW_PIN = GPIO %d | nivel inicial = %s\n",
                this->pin, digitalRead(this->pin) ? "HIGH" : "LOW");

  this->previousFlowSample = takeFlowSnapshot();
}

uint32_t Flux::loopFlowSensor() {
  if (millis() - (this->previousFlowSample).timeMs < FLOW_REPORT_INTERVAL_MS) {
    return;
  }

  const FlowSnapshot current = takeFlowSnapshot();
  const uint32_t elapsedMs = current.timeMs - (this->previousFlowSample).timeMs;
  const uint32_t pulses    = current.pulses - (this->previousFlowSample).pulses;
  this->previousFlowSample = current;

  const float frequencyHz = pulses * 1000.0f / elapsedMs;
  const float lpm = frequencyHz / FLOW_HZ_PER_LPM;

  Serial.printf("nivel=%s | pulsos=%lu | total=%lu | %.2f Hz | %.2f L/min\n",
                digitalRead(this->pin) ? "HIGH" : "LOW",
                pulses, current.pulses, frequencyHz, lpm);

  return pulses;
}

Level::Level(const int pin, 
             const bool ativoEmBaixoNivel, 
             const uint8_t limiteConfirmacao): estadoLiquido(false),
                                               estadoCandidato(false),
                                               contagemIgual(0),
                                               ativoEmBaixoNivel(ativoEmBaixoNivel),
                                               limiteConfirmacaoLeitura(limiteConfirmacao),
                                               pin(pin)
{}

bool Level::lerLiquidoDetectado() {
  int leitura = digitalRead(this->pin);
  return this->ativoEmBaixoNivel ? (leitura == LOW) : (leitura == HIGH);
}

void Level::setupLevelSensor() {
  // NPN com pull-up externo de 10k: INPUT. Sem ele: INPUT_PULLUP.
  // Y25-V / PNP com divisor: INPUT.
  pinMode(this->pin, INPUT);

  this->estadoLiquido = this->lerLiquidoDetectado();
  this->estadoCandidato = this->estadoLiquido;
  Serial.println("Monitor XKC-Y25 iniciado...");
  Serial.println(this->estadoLiquido ? "Status: LIQUIDO DETECTADO" : "Status: SEM LIQUIDO");
}

uint32_t Level::loopLevelSensor() {
  bool leitura = lerLiquidoDetectado();
  if (leitura == this->estadoCandidato) {
    if (this->contagemIgual < this->limiteConfirmacaoLeitura) this->contagemIgual++;
  } else {
    this->estadoCandidato = leitura;
    this->contagemIgual = 1;
  }

  if (this->contagemIgual >= this->limiteConfirmacaoLeitura && this->estadoCandidato != this->estadoLiquido) {
    this->estadoLiquido = this->estadoCandidato;
    Serial.println(this->estadoLiquido ? "Status: LIQUIDO DETECTADO" : "Status: SEM LIQUIDO");
  }

  return (uint32_t) estadoLiquido;
}