#include "data.h"

Data::Data(): water_pump(0),
              valve_1(0),
              valve_2(0),
              valve_3(0),
              valve_4(0),
              flux_main(0),
              flux_1(0),
              flux_2(0),
              flux_3(0),
              flux_4(0),
              level_main(0),
              level_1(0),
              level_2(0),
              level_3(0),
              level_4(0),
              buffer({0}),
              buffer_size_bytes(sizeof(uint32_t) * static_cast<int>(Devices::Count))
              
{}

void Data::update_buffer(){
    buffer[static_cast<int>(Devices::Water_Pump)] = this->water_pump;

    buffer[static_cast<int>(Devices::Valve_1)] = this->valve_1;
    buffer[static_cast<int>(Devices::Valve_2)] = this->valve_2;
    buffer[static_cast<int>(Devices::Valve_3)] = this->valve_3;
    buffer[static_cast<int>(Devices::Valve_4)] = this->valve_4;

    buffer[static_cast<int>(Devices::Flux_Main)] = this->flux_main;
    buffer[static_cast<int>(Devices::Flux_1)] = this->flux_1;
    buffer[static_cast<int>(Devices::Flux_2)] = this->flux_2;
    buffer[static_cast<int>(Devices::Flux_3)] = this->flux_3;
    buffer[static_cast<int>(Devices::Flux_4)] = this->flux_4;

    buffer[static_cast<int>(Devices::Level_Main)] = this->level_main;
    buffer[static_cast<int>(Devices::Level_1)] = this->level_1;
    buffer[static_cast<int>(Devices::Level_2)] = this->level_2;
    buffer[static_cast<int>(Devices::Level_3)] = this->level_3;
    buffer[static_cast<int>(Devices::Level_4)] = this->level_4;
}

void Data::update_after_received(const uint32_t *received_data){
    this->water_pump = received_data[static_cast<int>(Devices::Water_Pump)];

    this->valve_1 = received_data[static_cast<int>(Devices::Valve_1)];
    this->valve_2 = received_data[static_cast<int>(Devices::Valve_2)];
    this->valve_3 = received_data[static_cast<int>(Devices::Valve_3)];
    this->valve_4 = received_data[static_cast<int>(Devices::Valve_4)];
}

uint32_t *Data::get_buffer(){
    return this->buffer;
}

uint8_t *Data::get_buffer_8bits(){
    return (uint8_t *) this->buffer;
}

size_t Data::get_buffer_size(){
    return this->buffer_size_bytes;
}

size_t format_send_data(int input_data[], int input_size, int output_data[], int output_size, uint8_t* final_data){
//Deprecated
    size_t total_size = (input_size + output_size) * sizeof(int);

    int *temp_ptr = (int *) final_data;
    for(int i=0;i<input_size;i++){
        temp_ptr[i] = input_data[i];
    }
    for(int j=input_size;j<input_size+output_size;j++){
        temp_ptr[j] = output_data[j-input_size];
    }

    return total_size;
}