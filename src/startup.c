/* Startup code for Renesas RZ/A1H (ARM Cortex-A9) */

#include <stdint.h>

/* Vector table */
typedef void (*vector_func_t)(void);

extern void Reset_Handler(void);
extern void NMI_Handler(void);
extern void HardFault_Handler(void);
extern void MemManage_Handler(void);
extern void BusFault_Handler(void);
extern void UsageFault_Handler(void);
extern void SVC_Handler(void);
extern void DebugMon_Handler(void);
extern void PendSV_Handler(void);
extern void SysTick_Handler(void);

/* External interrupt handlers (IRQ0-IRQ63) */
extern void IRQ0_Handler(void);
extern void IRQ1_Handler(void);
extern void IRQ2_Handler(void);
extern void IRQ3_Handler(void);

/* Default handler */
void Default_Handler(void);

/* Vector table in .vectors section */
__attribute__((section(".vectors"), used))
const vector_func_t vector_table[] = {
    (vector_func_t)0x00000000,        /* Initial SP - set by linker */
    Reset_Handler,                     /* Reset */
    NMI_Handler,                       /* NMI */
    HardFault_Handler,                 /* Hard Fault */
    MemManage_Handler,                 /* MPU Fault */
    BusFault_Handler,                  /* Bus Fault */
    UsageFault_Handler,                /* Usage Fault */
    0,                                 /* Reserved */
    0,                                 /* Reserved */
    0,                                 /* Reserved */
    0,                                 /* Reserved */
    SVC_Handler,                       /* SVCall */
    DebugMon_Handler,                  /* Debug Monitor */
    0,                                 /* Reserved */
    PendSV_Handler,                    /* PendSV */
    SysTick_Handler,                   /* SysTick */
    
    /* External Interrupts */
    IRQ0_Handler, IRQ1_Handler, IRQ2_Handler, IRQ3_Handler,
    /* ... add more IRQ handlers as needed */
};

/* External symbols from linker script */
extern uint32_t _sidata;
extern uint32_t _sdata;
extern uint32_t _edata;
extern uint32_t _sbss;
extern uint32_t _ebss;
extern uint32_t _stack_top;

/* C runtime initialization */
void __libc_init_array(void);

/* Main entry point */
extern int main(void);

/* Reset handler */
void Reset_Handler(void)
{
    /* Copy .data section from flash to RAM */
    uint32_t *src = &_sidata;
    uint32_t *dst = &_sdata;
    uint32_t *end = &_edata;
    
    while (dst < end) {
        *dst++ = *src++;
    }
    
    /* Zero .bss section */
    dst = &_sbss;
    end = &_ebss;
    
    while (dst < end) {
        *dst++ = 0;
    }
    
    /* Call C++ constructors if any */
    __libc_init_array();
    
    /* Call main */
    main();
    
    /* Should never reach here */
    while (1) {}
}

/* Default interrupt handler */
void Default_Handler(void)
{
    while (1) {}
}

/* Fault handlers */
void NMI_Handler(void) { Default_Handler(); }
void HardFault_Handler(void) { Default_Handler(); }
void MemManage_Handler(void) { Default_Handler(); }
void BusFault_Handler(void) { Default_Handler(); }
void UsageFault_Handler(void) { Default_Handler(); }
void SVC_Handler(void) { Default_Handler(); }
void DebugMon_Handler(void) { Default_Handler(); }
void PendSV_Handler(void) { Default_Handler(); }
void SysTick_Handler(void) { Default_Handler(); }

/* External IRQ handlers */
void IRQ0_Handler(void) { Default_Handler(); }
void IRQ1_Handler(void) { Default_Handler(); }
void IRQ2_Handler(void) { Default_Handler(); }
void IRQ3_Handler(void) { Default_Handler(); }