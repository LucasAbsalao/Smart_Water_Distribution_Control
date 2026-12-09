#include <Arduino.h>

constexpr uint32_t FLOW_REPORT_INTERVAL_MS = 1000;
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
    void setupFlowSensor();
    uint32_t loopFlowSensor();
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
    void setupLevelSensor();
    uint32_t loopLevelSensor();
};