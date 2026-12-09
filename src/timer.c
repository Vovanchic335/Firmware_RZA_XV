#include "timer.h"
#include "rza1h.h"

/* MTU3a register offsets for each channel */
#define MTU_TSTR        0x0000  /* Timer start register */
#define MTU_TSYR        0x0004  /* Timer sync register */
#define MTU_TCR         0x0010  /* Timer control register (per channel) */
#define MTU_TIOR        0x0014  /* Timer I/O control register */
#define MTU_TCNT        0x0018  /* Timer counter */
#define MTU_TGRA        0x001C  /* Timer general register A */
#define MTU_TGRB        0x0020  /* Timer general register B */
#define MTU_TCR2        0x0024  /* Timer control register 2 */
#define MTU_TIER        0x0028  /* Timer interrupt enable register */
#define MTU_TSR         0x002C  /* Timer status register */

static volatile uint32_t* mtu_reg(timer_ch_t ch, uint32_t offset)
{
    return (volatile uint32_t*)(MTU_BASE + (ch * 0x100) + offset);
}

static uint32_t timer_clk_hz[TIMER_CH_MAX] = {0};
static void (*timer_callback[TIMER_CH_MAX])(void) = {0};

void timer_init(timer_ch_t ch, uint32_t sysclk_hz)
{
    if (ch >= TIMER_CH_MAX) return;
    
    timer_clk_hz[ch] = sysclk_hz / 4;  /* P0/4 clock */
    
    /* Stop timer */
    volatile uint32_t* tstr = mtu_reg(ch, MTU_TSTR);
    *tstr &= ~(1u << ch);
    
    /* Configure TCR - use P0/4, clear on TGRA match */
    volatile uint32_t* tcr = mtu_reg(ch, MTU_TCR);
    *tcr = 0x00000001;  /* TPSC=1 (P0/4), CCLR=1 (clear on TGRA) */
    
    /* Configure TIOR - output disabled, TGRA compare match */
    volatile uint32_t* tior = mtu_reg(ch, MTU_TIOR);
    *tior = 0x00000050;  /* IOA=5 (compare match), IOB=0 */
    
    /* Enable compare match A interrupt */
    volatile uint32_t* tier = mtu_reg(ch, MTU_TIER);
    *tier = 0x00000001;  /* TGIEA = 1 */
    
    /* Clear status */
    volatile uint32_t* tsr = mtu_reg(ch, MTU_TSR);
    *tsr = 0;
}

void timer_start_us(timer_ch_t ch, uint32_t us, timer_mode_t mode)
{
    if (ch >= TIMER_CH_MAX) return;
    
    uint32_t ticks = (timer_clk_hz[ch] / 1000000) * us;
    
    volatile uint32_t* tgra = mtu_reg(ch, MTU_TGRA);
    *tgra = ticks;
    
    volatile uint32_t* tcnt = mtu_reg(ch, MTU_TCNT);
    *tcnt = 0;
    
    /* Configure mode */
    volatile uint32_t* tcr = mtu_reg(ch, MTU_TCR);
    if (mode == TIMER_MODE_ONESHOT) {
        *tcr |= (1u << 5);  /* CCLR=2 (clear on TGRA, one-shot) */
    }
    
    /* Start timer */
    volatile uint32_t* tstr = mtu_reg(ch, MTU_TSTR);
    *tstr |= (1u << ch);
}

void timer_start_ms(timer_ch_t ch, uint32_t ms, timer_mode_t mode)
{
    timer_start_us(ch, ms * 1000, mode);
}

void timer_stop(timer_ch_t ch)
{
    if (ch >= TIMER_CH_MAX) return;
    
    volatile uint32_t* tstr = mtu_reg(ch, MTU_TSTR);
    *tstr &= ~(1u << ch);
}

bool timer_expired(timer_ch_t ch)
{
    if (ch >= TIMER_CH_MAX) return true;
    
    volatile uint32_t* tsr = mtu_reg(ch, MTU_TSR);
    return (*tsr & 0x1) != 0;  /* TGF bit */
}

void timer_delay_us(timer_ch_t ch, uint32_t us)
{
    timer_start_us(ch, us, TIMER_MODE_ONESHOT);
    while (!timer_expired(ch)) {}
    timer_stop(ch);
}

void timer_delay_ms(timer_ch_t ch, uint32_t ms)
{
    timer_delay_us(ch, ms * 1000);
}

uint32_t timer_get_counter(timer_ch_t ch)
{
    if (ch >= TIMER_CH_MAX) return 0;
    
    volatile uint32_t* tcnt = mtu_reg(ch, MTU_TCNT);
    return *tcnt;
}

void timer_set_callback(timer_ch_t ch, void (*callback)(void))
{
    if (ch < TIMER_CH_MAX) {
        timer_callback[ch] = callback;
    }
}

/* Interrupt handlers - called from startup.c */
void MTU0_TGIA0_Handler(void)
{
    volatile uint32_t* tsr = mtu_reg(TIMER_CH0, MTU_TSR);
    *tsr &= ~0x1;  /* Clear TGF */
    
    if (timer_callback[TIMER_CH0]) {
        timer_callback[TIMER_CH0]();
    }
}

void MTU1_TGIA1_Handler(void)
{
    volatile uint32_t* tsr = mtu_reg(TIMER_CH1, MTU_TSR);
    *tsr &= ~0x1;
    
    if (timer_callback[TIMER_CH1]) {
        timer_callback[TIMER_CH1]();
    }
}

void MTU2_TGIA2_Handler(void)
{
    volatile uint32_t* tsr = mtu_reg(TIMER_CH2, MTU_TSR);
    *tsr &= ~0x1;
    
    if (timer_callback[TIMER_CH2]) {
        timer_callback[TIMER_CH2]();
    }
}

void MTU3_TGIA3_Handler(void)
{
    volatile uint32_t* tsr = mtu_reg(TIMER_CH3, MTU_TSR);
    *tsr &= ~0x1;
    
    if (timer_callback[TIMER_CH3]) {
        timer_callback[TIMER_CH3]();
    }
}