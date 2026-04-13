#include "audio.h"
#include "esp_adc/adc_continuous.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define MIC_ADC_CHANNEL    ADC_CHANNEL_0   // GPIO1
#define SAMPLE_RATE_HZ     16000
#define BUFFER_SIZE        1024

static const char *TAG = "audio";
static adc_continuous_handle_t adc_handle = NULL;

void audio_init(void)
{
    // ADC 연속 읽기 설정
    adc_continuous_handle_cfg_t adc_config = {
        .max_store_buf_size = 4096,
        .conv_frame_size = BUFFER_SIZE,
    };
    adc_continuous_new_handle(&adc_config, &adc_handle);

    adc_digi_pattern_config_t adc_pattern = {
        .atten = ADC_ATTEN_DB_12,
        .channel = MIC_ADC_CHANNEL,
        .unit = ADC_UNIT_1,
        .bit_width = ADC_BITWIDTH_12,
    };

    adc_continuous_config_t dig_cfg = {
        .sample_freq_hz = SAMPLE_RATE_HZ,
        .conv_mode = ADC_CONV_SINGLE_UNIT_1,
        .format = ADC_DIGI_OUTPUT_FORMAT_TYPE1,
        .pattern_num = 1,
        .adc_pattern = &adc_pattern,
    };
    adc_continuous_config(adc_handle, &dig_cfg);
    adc_continuous_start(adc_handle);

    ESP_LOGI(TAG, "마이크 캡처 시작 (GPIO1, %dHz)", SAMPLE_RATE_HZ);
}

// 오디오 데이터 읽기 + 시리얼 출력 (파형 확인용)
void audio_read_task(void *param)
{
    uint8_t result[BUFFER_SIZE] = {0};
    uint32_t ret_num = 0;

    while (1) {
        if (adc_continuous_read(adc_handle, result, BUFFER_SIZE, &ret_num, pdMS_TO_TICKS(100)) == ESP_OK) {
            // 시리얼 플로터용 출력 (파형 확인)
            for (int i = 0; i < ret_num; i += sizeof(adc_digi_output_data_t)) {
                adc_digi_output_data_t *data = (adc_digi_output_data_t *)&result[i];
                printf("%d\n", data->type2.data);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}