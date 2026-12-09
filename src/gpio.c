#include "gpio.h"
#include "rza1h.h"

/* GPIO register offsets */
#define GPIO_PN        0x00   /* Port register */
#define GPIO_PSR       0x04   /* Port set/reset register */
#define GPIO_PPR       0x08   /* Port pull register */
#define GPIO_PM        0x0C   /* Port mode register */
#define GPIO_PMC       0x10   /* Port mode control register */
#define GPIO_PFC       0x14   /* Port function control register */
#define GPIO_PFCE      0x18   /* Port function control expand register */
#define GPIO_PNOT      0x1C   /* Port NOT register */
#define GPIO_PMSR      0x20   /* Port mode set/reset register */
#define GPIO_PMCSR     0x24   /* Port mode control set/reset register */
#define GPIO_PFCSR     0x28   /* Port function control set/reset register */
#define GPIO_PFCESR    0x2C   /* Port function control expand set/reset register */

static volatile uint32_t* gpio_reg(gpio_port_t port, uint32_t offset)
{
    return (volatile uint32_t*)(GPIO_PORT(port) + offset);
}

void gpio_init(gpio_port_t port)
{
    /* Enable port clock - port is always enabled on RZ/A1H */
    (void)port;
}

void gpio_set_direction(gpio_port_t port, gpio_pin_t pin, gpio_dir_t dir)
{
    volatile uint32_t* pm = gpio_reg(port, GPIO_PM);
    volatile uint32_t* pmcsr = gpio_reg(port, GPIO_PMCSR);
    
    if (dir == GPIO_DIR_OUTPUT) {
        *pmcsr = (1u << (pin + 16));  /* Set mode to output */
    } else {
        *pmcsr = (1u << pin);         /* Set mode to input */
    }
}

void gpio_set_function(gpio_port_t port, gpio_pin_t pin, gpio_func_t func)
{
    volatile uint32_t* pfcsr = gpio_reg(port, GPIO_PFCSR);
    volatile uint32_t* pfc = gpio_reg(port, GPIO_PFC);
    volatile uint32_t* pfce = gpio_reg(port, GPIO_PFCE);
    volatile uint32_t* pfcers = gpio_reg(port, GPIO_PFCESR);
    
    /* Configure PFC and PFCE for function selection */
    uint32_t pfc_val = *pfc;
    uint32_t pfce_val = *pfce;
    
    /* Clear bits for this pin */
    pfc_val &= ~(3u << (pin * 2));
    pfce_val &= ~(1u << pin);
    
    /* Set function */
    switch (func) {
        case GPIO_FUNC_GPIO:
            pfc_val |= (0u << (pin * 2));
            pfce_val |= (0u << pin);
            break;
        case GPIO_FUNC_ALT1:
            pfc_val |= (1u << (pin * 2));
            pfce_val |= (0u << pin);
            break;
        case GPIO_FUNC_ALT2:
            pfc_val |= (2u << (pin * 2));
            pfce_val |= (1u << pin);
            break;
        case GPIO_FUNC_ALT3:
            pfc_val |= (3u << (pin * 2));
            pfce_val |= (1u << pin);
            break;
    }
    
    *pfc = pfc_val;
    *pfce = pfce_val;
    
    /* Update PMC to enable peripheral function */
    if (func != GPIO_FUNC_GPIO) {
        *pfcsr = (1u << (pin + 16));  /* Set PMC bit */
    } else {
        *pfcsr = (1u << pin);         /* Clear PMC bit */
    }
}

void gpio_set_pull(gpio_port_t port, gpio_pin_t pin, gpio_pull_t pull)
{
    volatile uint32_t* ppr = gpio_reg(port, GPIO_PPR);
    
    /* Clear pull bits for this pin (2 bits per pin) */
    *ppr &= ~(3u << (pin * 2));
    
    /* Set pull configuration */
    *ppr |= (pull << (pin * 2));
}

void gpio_write(gpio_port_t port, gpio_pin_t pin, gpio_level_t level)
{
    volatile uint32_t* psr = gpio_reg(port, GPIO_PSR);
    
    if (level == GPIO_HIGH) {
        *psr = (1u << pin);           /* Set bit */
    } else {
        *psr = (1u << (pin + 16));    /* Clear bit */
    }
}

gpio_level_t gpio_read(gpio_port_t port, gpio_pin_t pin)
{
    volatile uint32_t* pn = gpio_reg(port, GPIO_PN);
    return (*pn & (1u << pin)) ? GPIO_HIGH : GPIO_LOW;
}

void gpio_toggle(gpio_port_t port, gpio_pin_t pin)
{
    volatile uint32_t* pnot = gpio_reg(port, GPIO_PNOT);
    *pnot = (1u << pin);
}

void gpio_write_mask(gpio_port_t port, uint16_t mask, uint16_t value)
{
    volatile uint32_t* psr = gpio_reg(port, GPIO_PSR);
    *psr = (mask & value) | ((~value & mask) << 16);
}

uint16_t gpio_read_mask(gpio_port_t port, uint16_t mask)
{
    volatile uint32_t* pn = gpio_reg(port, GPIO_PN);
    return (uint16_t)(*pn & mask);
}