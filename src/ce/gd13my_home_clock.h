#ifndef GD13MY_HOME_CLOCK_H
#define GD13MY_HOME_CLOCK_H

#include "ce_minimal.h"

#define I30_HOME_CLOCK_CLASS L"I30.GD13MY.Home.Clock.1"
#define I30_HOME_PROJECTION_CLASS L"I30.GD13MY.NavigationProjection.1"
#define I30_HOME_CLOCK_REQUEST 0x8053U
#define I30_HOME_CLOCK_REQUEST_MS 8000U

int i30_home_clock_preference(void);
int i30_home_save_clock_preference(int home);

#endif
