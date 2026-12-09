#ifndef TIMER_H
#define TIMER_H

#include "rza1h.h"

typedef enum {
    TIMER_CH0 = 0,
    TIMER_CH1,
    TIMER_CH2,
    TIMER_CH3,
    TIMER_CH_MAX
} timer_ch_t;

typedef enum {
    TIMER_MODE_ONESHOT = 0,
    TIMER_MODE_PERIODIC,
    TIMER_MODE_PWM,
} timer_mode_t;

/* Initialize timer channel */
void timer_init(timer_ch_t ch, uint32_t sysclk_hz);

/* Start timer in microseconds */
void timer_start_us(timer_ch_t ch, uint32_t us, timer_mode_t mode);

/* Start timer in milliseconds */
void timer_start_ms(timer_ch_t ch, uint32_t ms, timer_mode_t mode);

/* Stop timer */
void timer_stop(timer_ch_t ch);

/* Check if timer expired */
bool timer_expired(timer_ch_t ch);

/* Delay in microseconds (blocking) */
void timer_delay_us(timer_ch_t ch, uint32_t us);

/* Delay in milliseconds (blocking) */
void timer_delay_ms(timer_ch_t ch, uint32_t ms);

/* Get current timer counter */
uint32_t timer_get_counter(timer_ch_t ch);

/* Set timer interrupt callback */
void timer_set_callback(timer_ch_t ch, void (*callback)(void));

#endif /* TIMER_H */