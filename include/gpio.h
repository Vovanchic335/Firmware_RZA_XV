#ifndef GPIO_H
#define GPIO_H

#include "rza1h.h"

typedef enum {
    GPIO_PORT_0 = 0,
    GPIO_PORT_1,
    GPIO_PORT_2,
    GPIO_PORT_3,
    GPIO_PORT_4,
    GPIO_PORT_5,
    GPIO_PORT_6,
    GPIO_PORT_7,
    GPIO_PORT_8,
    GPIO_PORT_9,
    GPIO_PORT_10,
    GPIO_PORT_11,
    GPIO_PORT_MAX
} gpio_port_t;

typedef enum {
    GPIO_PIN_0  = 0,
    GPIO_PIN_1  = 1,
    GPIO_PIN_2  = 2,
    GPIO_PIN_3  = 3,
    GPIO_PIN_4  = 4,
    GPIO_PIN_5  = 5,
    GPIO_PIN_6  = 6,
    GPIO_PIN_7  = 7,
    GPIO_PIN_8  = 8,
    GPIO_PIN_9  = 9,
    GPIO_PIN_10 = 10,
    GPIO_PIN_11 = 11,
    GPIO_PIN_12 = 12,
    GPIO_PIN_13 = 13,
    GPIO_PIN_14 = 14,
    GPIO_PIN_15 = 15,
} gpio_pin_t;

typedef enum {
    GPIO_DIR_INPUT  = 0,
    GPIO_DIR_OUTPUT = 1,
} gpio_dir_t;

typedef enum {
    GPIO_LOW  = 0,
    GPIO_HIGH = 1,
} gpio_level_t;

typedef enum {
    GPIO_PULL_NONE = 0,
    GPIO_PULL_UP   = 1,
    GPIO_PULL_DOWN = 2,
} gpio_pull_t;

typedef enum {
    GPIO_FUNC_GPIO = 0,
    GPIO_FUNC_ALT1 = 1,
    GPIO_FUNC_ALT2 = 2,
    GPIO_FUNC_ALT3 = 3,
} gpio_func_t;

/* Initialize GPIO port */
void gpio_init(gpio_port_t port);

/* Set pin direction */
void gpio_set_direction(gpio_port_t port, gpio_pin_t pin, gpio_dir_t dir);

/* Set pin function (GPIO/alternate) */
void gpio_set_function(gpio_port_t port, gpio_pin_t pin, gpio_func_t func);

/* Set pull-up/down */
void gpio_set_pull(gpio_port_t port, gpio_pin_t pin, gpio_pull_t pull);

/* Write pin level */
void gpio_write(gpio_port_t port, gpio_pin_t pin, gpio_level_t level);

/* Read pin level */
gpio_level_t gpio_read(gpio_port_t port, gpio_pin_t pin);

/* Toggle pin */
void gpio_toggle(gpio_port_t port, gpio_pin_t pin);

/* Set multiple pins */
void gpio_write_mask(gpio_port_t port, uint16_t mask, uint16_t value);

/* Read multiple pins */
uint16_t gpio_read_mask(gpio_port_t port, uint16_t mask);

#endif /* GPIO_H */