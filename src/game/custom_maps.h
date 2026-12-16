#ifndef OE2_CUSTOM_MAPS_H
#define OE2_CUSTOM_MAPS_H

#include "game.h"

/* Change Map appends negative actions for BSP files and page navigation. */
void CustomMaps_append(Menu *menu, MenuSystem *ms);
int CustomMaps_select(MenuSystem *ms, int action);
void CustomMaps_clear(void);
int CustomMaps_active(void);
int CustomMaps_override(int mapId);
void CustomMaps_open(InputStream *stream, String *name);
const char *CustomMaps_savePrefix(void);

#endif
