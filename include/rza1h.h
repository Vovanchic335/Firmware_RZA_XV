#ifndef RZA1H_H
#define RZA1H_H

#include <stdint.h>
#include <stdbool.h>

/* Cortex-A9 core registers */
#define SCS_BASE            0xE000E000
#define NVIC_BASE           (SCS_BASE + 0x0100)
#define SYSTICK_BASE        (SCS_BASE + 0x0010)

/* Interrupt Controller */
#define GIC_DIST_BASE       0xFC001000
#define GIC_CPU_BASE        0xFC002000

/* Clock Pulse Generator (CPG) */
#define CPG_BASE            0xFCFE0000
#define CPG_FRQCR           (CPG_BASE + 0x0000)
#define CPG_PLLCR           (CPG_BASE + 0x0004)
#define CPG_SCKCR           (CPG_BASE + 0x0010)

/* GPIO */
#define GPIO_BASE           0xFCFE1000
#define GPIO_PORT(n)        (GPIO_BASE + (n) * 0x1000)

/* Timer (MTU3a) */
#define MTU_BASE            0xFCF00000

/* Interrupt Controller */
#define INTC_BASE           0xFCFE0800

/* Peripheral base addresses */
#define RZA1H_PERIPH_BASE   0xFC000000

/* CPU control */
static inline void __enable_irq(void)
{
    __asm__ volatile ("cpsie i" ::: "memory");
}

static inline void __disable_irq(void)
{
    __asm__ volatile ("cpsid i" ::: "memory");
}

static inline void __dsb(void)
{
    __asm__ volatile ("dsb" ::: "memory");
}

static inline void __isb(void)
{
    __asm__ volatile ("isb" ::: "memory");
}

static inline void __dmb(void)
{
    __asm__ volatile ("dmb" ::: "memory");
}

/* Memory barriers */
#define DSB() __dsb()
#define ISB() __isb()
#define DMB() __dmb()

#endif /* RZA1H_H */