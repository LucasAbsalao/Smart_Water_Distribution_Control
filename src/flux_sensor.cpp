
#include <Arduino.h>
#include "config.h"

constexpr uint32_t FLOW_REPORT_INTERVAL_MS = 1000;
constexpr float FLOW_HZ_PER_LPM = 7.5f;

struct FlowSnapshot {
  uint32_t timeMs;
  uint32_t pulses;
};

volatile uint32_t flowPulseCount = 0;
FlowSnapshot previousFlowSample;

void IRAM_ATTR onFlowPulse() {
  flowPulseCount = flowPulseCount + 1;
}

FlowSnapshot takeFlowSnapshot() {
  FlowSnapshot sample;
  noInterrupts();
  sample.timeMs = millis();
  sample.pulses = flowPulseCount;
  interrupts();
  return sample;
}

void setup() {
  Serial.begin(115200);
  delay(500);

  pinMode(FLOW_PIN, INPUT);
  attachInterrupt(digitalPinToInterrupt(FLOW_PIN), onFlowPulse, FALLING);

  Serial.printf("FLOW_PIN = GPIO %d | nivel inicial = %s\n",
                FLOW_PIN, digitalRead(FLOW_PIN) ? "HIGH" : "LOW");

  previousFlowSample = takeFlowSnapshot();
}

void loop() {
  if (millis() - previousFlowSample.timeMs < FLOW_REPORT_INTERVAL_MS) {
    return;
  }

  const FlowSnapshot current = takeFlowSnapshot();
  const uint32_t elapsedMs = current.timeMs - previousFlowSample.timeMs;
  const uint32_t pulses    = current.pulses - previousFlowSample.pulses;
  previousFlowSample = current;

  const float frequencyHz = pulses * 1000.0f / elapsedMs;
  const float lpm = frequencyHz / FLOW_HZ_PER_LPM;

  Serial.printf("nivel=%s | pulsos=%lu | total=%lu | %.2f Hz | %.2f L/min\n",
                digitalRead(FLOW_PIN) ? "HIGH" : "LOW",
                pulses, current.pulses, frequencyHz, lpm);
}