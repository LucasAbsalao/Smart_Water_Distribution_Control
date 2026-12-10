#pragma once
#include <Arduino.h>

constexpr float FLOW_HZ_PER_LPM = 7.5f;

typedef struct {
  uint32_t timeMs;
  uint32_t pulses;
} FlowSnapshot;

class Flux{
  public:
    FlowSnapshot previousFlowSample;
    volatile uint32_t &flowPulseCount;
    void (*isr)();
    const int pin;
    
    Flux(const int flux_pin, volatile uint32_t &flowPulseCountVariable, void (*func)());
    FlowSnapshot takeFlowSnapshot();
    void setup();
    uint32_t read();
};

class Level{
  public:
    bool estadoLiquido;
    bool estadoCandidato;
    uint8_t contagemIgual;
    const bool ativoEmBaixoNivel;
    const uint8_t limiteConfirmacaoLeitura;
    const int pin;

    Level(const int pin, const bool ativoEmBaixoNivel, const uint8_t limiteConfirmacao);
    bool lerLiquidoDetectado();
    void setup();
    uint32_t read();
};