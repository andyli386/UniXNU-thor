#pragma once
#include "tap_pc225.h"
#include <stdbool.h>
enum { ReturnDown=1, ReturnDrag, ReturnEnd, ReturnCancel };
PC225_LOCAL void return225_init(thread_t main);
PC225_LOCAL void return225_enable(void);
PC225_LOCAL bool return225_watching(void);
PC225_LOCAL void return225_invalidate_edge(void);
PC225_LOCAL bool return225_room(void);
PC225_LOCAL unsigned return225_edge(uint64_t touch, uint64_t window);
PC225_LOCAL void return225_delivery(unsigned token,unsigned phase,bool entering,bool completed);
PC225_LOCAL unsigned return225_pop_enter(void);
PC225_LOCAL void return225_pop_return(unsigned token);
PC225_LOCAL unsigned return225_interactive(unsigned token);
PC225_LOCAL void return225_outcome(unsigned token,unsigned outcome);
