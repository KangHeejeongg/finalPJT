#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "wifi_manager.h"
#include "audio.h"

void app_main(void)
{
    // wifi_init();
    audio_init();

    // 오디오 읽기 태스크 시작 (별도 스레드)
    xTaskCreate(audio_read_task, "audio_read", 4096, NULL, 5, NULL);

    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}