/* Main application for RZ/A1H */

#include "rza1h.h"
#include "gpio.h"
#include "timer.h"

/* LED pin definition (adjust for your board) */
#define LED_PORT    GPIO_PORT_0
#define LED_PIN     GPIO_PIN_0

/* System clock frequency */
#define SYSTEM_CLOCK_HZ    400000000UL

/* Delay using timer */
static void delay_ms(uint32_t ms)
{
    timer_delay_ms(TIMER_CH0, ms);
}

/* Board initialization */
static void board_init(void)
{
    /* Initialize system clocks */
    clock_init();
    
    /* Initialize GPIO for LED */
    gpio_init(LED_PORT);
    gpio_set_direction(LED_PORT, LED_PIN, GPIO_DIR_OUTPUT);
    gpio_write(LED_PORT, LED_PIN, GPIO_LOW);
    
    /* Initialize timer for delays */
    timer_init(TIMER_CH0, SYSTEM_CLOCK_HZ);
    
    /* Enable interrupts */
    __enable_irq();
}

int main(void)
{
    board_init();
    
    /* Blink LED */
    while (1) {
        gpio_write(LED_PORT, LED_PIN, GPIO_HIGH);
        delay_ms(500);
        gpio_write(LED_PORT, LED_PIN, GPIO_LOW);
        delay_ms(500);
    }
    
    return 0;
}