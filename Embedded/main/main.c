#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "wifi_manager.h"

void app_main(void)
{
    wifi_init();

    while (1) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}