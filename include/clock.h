#ifndef CLOCK_H
#define CLOCK_H

#include "rza1h.h"

void clock_init(void);
uint32_t clock_get_cpu_freq(void);
uint32_t clock_get_bus_freq(void);
uint32_t clock_get_periph_freq(void);

#endif /* CLOCK_H */