#pragma once

#include<stdint.h>
#include<stddef.h>

enum class Devices{
    Water_Pump = 0,
    Valve_1,
    Valve_2,
    Valve_3,
    Valve_4,
    Flux_Main,
    Flux_1,
    Flux_2,
    Flux_3,
    Flux_4,
    Level_Main,
    Level_1,
    Level_2,
    Level_3,
    Level_4,
    Count
};

class Data {
    public:
        // Attributes
        uint32_t water_pump;

        uint32_t valve_1;
        uint32_t valve_2;
        uint32_t valve_3;
        uint32_t valve_4;

        uint32_t flux_main;
        uint32_t flux_1;
        uint32_t flux_2;
        uint32_t flux_3;
        uint32_t flux_4;

        uint32_t level_main;
        uint32_t level_1;
        uint32_t level_2;
        uint32_t level_3;
        uint32_t level_4;

        uint32_t buffer[static_cast<int>(Devices::Count)];
        size_t buffer_size_bytes;


        // Methods
        Data();

        void update_buffer();

        // Getters
        uint32_t *get_buffer();
        uint8_t *get_buffer_8bits();
        size_t get_buffer_size();
};

// Deprecated
int format_send_data(int input_data[], int input_size, int output_data[], int output_size, uint8_t* &final_data);