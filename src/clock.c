#include "rza1h.h"

/* Clock initialization for RZ/A1H */
/* Default: 400 MHz CPU clock (PLL1 x20 from 20 MHz crystal) */

#define CPG_FRQCR   (*(volatile uint32_t*)0xFCFE0000)
#define CPG_PLLCR   (*(volatile uint32_t*)0xFCFE0004)
#define CPG_SCKCR   (*(volatile uint32_t*)0xFCFE0010)
#define CPG_PLL1CR  (*(volatile uint32_t*)0xFCFE0014)
#define CPG_PLL3CR  (*(volatile uint32_t*)0xFCFE001C)

void clock_init(void)
{
    /* 
     * RZ/A1H Clock Configuration:
     * EXTAL = 20 MHz (crystal)
     * PLL1 = 400 MHz (x20) -> CPU clock
     * PLL3 = 266.67 MHz (x40/3) -> Bus clocks
     */
    
    /* Step 1: Configure PLL1 for 400 MHz */
    /* PLL1CR: PLL1 enable, multiplier = 20 (0x13) */
    CPG_PLL1CR = (1u << 31) | (20u << 0);
    
    /* Wait for PLL1 lock */
    while (!(CPG_PLL1CR & (1u << 30))) {}
    
    /* Step 2: Configure PLL3 for 266.67 MHz */
    /* PLL3CR: PLL3 enable, multiplier = 40/3 */
    CPG_PLL3CR = (1u << 31) | (0x28u << 0);
    
    /* Wait for PLL3 lock */
    while (!(CPG_PLL3CR & (1u << 30))) {}
    
    /* Step 3: Configure clock dividers (SCKCR) */
    /* ICK=1/1, BCK=1/2, PCK=1/4 */
    CPG_SCKCR = (0u << 28) | (1u << 24) | (2u << 16) | (4u << 8);
    
    /* Step 4: Switch to PLL clocks (FRQCR) */
    /* CPUSEL=1 (PLL1), BUSSEL=1 (PLL3) */
    CPG_FRQCR = (1u << 16) | (1u << 0);
    
    /* Wait for clock switch */
    while (CPG_FRQCR & ((1u << 17) | (1u << 1))) {}
}