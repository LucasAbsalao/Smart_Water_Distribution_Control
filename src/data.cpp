#include<stdlib.h>

int format_send_data(int input_data[], int output_data[], uint8_t* &final_data){
    int input_size = sizeof(input_data)/sizeof(int);
    int output_size = sizeof(output_data)/sizeof(int);
    int total_size = input_size + output_size;
    
    int *buffer32 = (int *) malloc( total_size * sizeof(int));
    for(int i=0;i<input_size;i++){
        buffer32[i] = input_data[i];
    }
    for(int j=input_size;j<input_size+output_size;j++){
        buffer32[j] = output_data[j-input_size];
    }

    final_data = (uint8_t *) buffer32;
    return total_size;
}