/* Host smoke test. Run with dummy SDL video/audio and a scratch data folder
 * containing the four release files plus at least one valid BREW v10 map.
 * Only run on a disposable directory. This writes saves and preferences. */
#include <assert.h>
#include <stdio.h>
#include "settings.h"
#include "oe_lang.h"
#include "custom_maps.h"

static Applet *app;
static int ticks;
static void run(int n)
{
    while (n--) {
        Plat_setVirtualClock(1, 1000 + (++ticks)*40);
        Applet_Tick(app);
        assert(!app->errorCode);
    }
}
static void key(int k)
{
    Applet_HandleEvent(app, EVT_KEY, k, 0);
    run(1);
}
static void screen(int w, int h)
{
    Canvas *cv = app->canvas;
    int x = cv->viewX, y = cv->viewY, state = cv->state;
    assert(App_resize(app, w, h));
    assert(cv->viewX == x && cv->viewY == y && state == cv->state);
    assert(app->render->width == w && app->render->fbDib->cy == h);
    assert(app->render->fbDib->pBmp == (uint8_t*)Brew_screen()->px);
    assert(Brew_screen()->width == w && Brew_screen()->height == h);
    run(2);
}
static void capture(const char *file)
{
    IBitmap *b = Brew_screen();
    FILE *f = fopen(file, "wb");
    assert(f);
    fprintf(f, "P6\n%d %d\n255\n", b->width, b->height);
    for (int i = 0; i < b->height * b->width; i++) {
        uint16_t c = b->px[i];
        fputc((c >> 11) * 255 / 31, f);
        fputc(((c >> 5) & 63) * 255 / 63, f);
        fputc((c & 31) * 255 / 31, f);
    }
    fclose(f);
}

/* Bounds of lit pixels in a black test frame. Coordinates are physical.
 * Sampling the framebuffer catches an unscaled blit even if the setting
 * and logical layout both report the desired scale. */
typedef struct { int x0, y0, x1, y1; } Bounds;
static Bounds ink(int x0, int y0, int x1, int y1)
{
    IBitmap *b = Brew_screen();
    Bounds r = {x1, y1, x0, y0};
    assert(0 <= x0 && x1 <= b->width && 0 <= y0 && y1 <= b->height);
    for (int y = y0; y < y1; ++y)
        for (int x = x0; x < x1; ++x)
            if (b->px[y*b->pitch+x]) {
                if (x < r.x0) r.x0 = x;
                if (y < r.y0) r.y0 = y;
                if (x + 1 > r.x1) r.x1 = x + 1;
                if (y + 1 > r.y1) r.y1 = y + 1;
            }
    assert(r.x0 < r.x1 && r.y0 < r.y1);
    return r;
}

static void checkFont(Bounds box, int scale, int large)
{
    /* Eight H glyphs. Native small ink is 6x8, large is 8x12.
     * The seven advances are 7 and 10 pixels, respectively. */
    int w = large ? 78 : 55, h = large ? 12 : 8;
    assert(abs((box.x1 - box.x0)*100 - w*scale) <= 300);
    assert(abs((box.y1 - box.y0)*100 - h*scale) <= 150);
}

static void checkUi(int scale, const char *file)
{
    Canvas *cv = app->canvas;
    IBitmap *b = Brew_screen();
    int w = b->width, h = b->height;
    assert(Settings_hudScale() == scale);
    assert(app->render->width == w && app->render->fbDib->cy == h);
    assert(app->render->fbDib->pBmp == (uint8_t*)b->px);
    assert(abs(cv->screenRect[2]*scale - w*100) <= 2*scale);
    assert(abs(cv->screenRect[3]*scale - h*100) <= 2*scale);
    assert(cv->hasStatusBar && abs(cv->screenRect[3] - cv->usableHeight - 20) <= 1);
    capture(file);

    /* Preserve the real frame, labels and input delay while isolating the
     * two bitmap fonts, left/right text and bar from the 3D background. */
    size_t bytes = (size_t)b->pitch*h*sizeof(*b->px);
    uint16_t *saved = malloc(bytes);
    assert(saved);
    memcpy(saved, b->px, bytes);
    String sample, left, right;
    int wait = cv->waitTime;
    cv->waitTime = 0;
    String_ctorCopy(&left, &cv->softKeyLeft);
    String_ctorCopy(&right, &cv->softKeyRight);
    String_ctorCStr(&sample, "HHHHHHHH");
    IDISPLAY_ClearScreen(0);
    Canvas_drawStringFlags(cv, &sample, cv->screenCenterX, 25, 0x30, 0);
    Canvas_drawStringFlags(cv, &sample, cv->screenCenterX, 60, 0x30, 1);
    Canvas_drawSoftKeys_10c68(cv, &sample, &sample, 0);
    int split = 42*scale/100, bar = h - 24*scale/100;
    Bounds small = ink(0, 0, w, split);
    Bounds large = ink(0, split, w, bar);
    Bounds l = ink(0, bar, w/2, h), r = ink(w/2, bar, w, h);
    checkFont(small, scale, 0);
    checkFont(large, scale, 1);
    checkFont(l, scale, 0);
    checkFont(r, scale, 0);
    assert(abs(small.x0 + small.x1 - w) <= 8);
    assert(abs(large.x0 + large.x1 - w) <= 8);
    assert(l.x0 > 0 && r.x1 < w && abs(l.y0 - r.y0) <= 1);
    assert(abs((h - l.y0)*100 - 14*scale) <= 3*scale);

    IDISPLAY_ClearScreen(0);
    Canvas_drawSoftKeys_10c68(cv, &left, &right, 1);
    Bounds strip = ink(0, 0, w, h);
    assert(strip.x0 <= 2 && strip.x1 >= w-2 && strip.y1 >= h - 2*scale/100);
    assert(abs((strip.y1 - strip.y0)*100 - 20*scale) <= 2*scale);
    cv->waitTime = wait;
    String_dtor(&sample, 0);
    String_dtor(&right, 0);
    String_dtor(&left, 0);
    memcpy(b->px, saved, bytes);
    free(saved);
}

/* Cycle the same menu action a player uses, including the wrap to 100%. */
static void gameScale(int scale, const char *file)
{
    MenuSystem *ms = app->menuSystem;
    MenuSystem_setMenu(ms, 0x66);
    for (int i = 0; i < 5 && Settings_hudScale() != scale; ++i) {
        ms->selectedIndex = ms->numItems - 1;
        MenuSystem_select(ms);
        run(1);
    }
    MenuSystem_setMenu(ms, 0);
    run(2);
    assert(CustomMaps_active() && app->render->numNodes > 0);
    checkUi(scale, file);
}

/* Port attribution belongs on About, ahead of the EA support block. */
static void checkAbout(const char *file)
{
    MenuSystem *ms = app->menuSystem;
    MenuSystem_setMenu(ms, 8);
    run(2);
    int author = -1, support = -1;
    for (int i = 0; i < ms->numItems; i++) {
        const char *line = ms->items[i].text.buf;
        if (!line) continue;
        if (strstr(line, "The.GreX")) author = i;
        if (strstr(line, "help@eamobile.com")) support = i;
    }
    assert(author >= 0 && author < support && support < ms->visibleItems);
    capture(file);
    MenuSystem_setMenu(ms, 0x11);
    run(2);
}

int main(void)
{
    assert(!Brew_init("data", 240, 320));
    assert(!Plat_init(240, 320, "test"));
    Plat_setVirtualClock(1, 1000);
    assert(oe_ru_available());
    Plat_fileRemove("Display.cfg");
    app = App_create(240, 320);
    assert(app);
    Applet_HandleEvent(app, EVT_APP_START, 0, 0);
    run(3);
    capture("chooser.ppm");
    key(AVK_DOWN);
    key(AVK_SELECT);
    assert(oe_ru_active());
    MenuSystem *ms = app->menuSystem;
    Canvas_backToMain(app->canvas, 0);
    MenuSystem_setMenu(ms, 0x11);
    run(1);
    int rows = ms->numItems;
    assert(rows >= 5);
    screen(176,220);
    assert(ms->numItems == rows-1 && Settings_hudScale() == 100);
    screen(240,320);
    assert(ms->numItems == rows);
    ms->selectedIndex = rows-2;
    MenuSystem_select(ms);
    key(AVK_DOWN);
    key(AVK_SELECT);
    assert(!oe_ru_active());
    checkAbout("about_en.ppm");
    ms->selectedIndex = rows-2;
    MenuSystem_select(ms);
    key(AVK_UP);
    key(AVK_SELECT);
    assert(oe_ru_active());
    run(2);
    checkUi(100, "options_portrait_100.ppm");
    ms->selectedIndex = rows-1;
    MenuSystem_select(ms);
    assert(Settings_hudScale() == 125);
    run(2);
    checkUi(125, "options_portrait_125.ppm");
    screen(320,240);
    MenuSystem_select(ms);
    assert(Settings_hudScale() == 150);
    run(2);
    checkUi(150, "options_landscape_150.ppm");
    MenuSystem_setMenu(ms, 3);
    run(2);
    capture("main_landscape_150.ppm");
    ms->selectedIndex = ms->numItems-1;
    run(1);
    capture("main_landscape_last.ppm");
    assert(ms->selectedIndex < ms->scrollIndex + ms->visibleItems);
    MenuSystem_setMenu(ms, 0x14);
    run(2);
    capture("sound_landscape.ppm");
    assert(ms->numItems <= ms->visibleItems);
    MenuSystem_setMenu(ms, 0x11);
    ms->selectedIndex = rows-1;
    screen(352,416);
    checkUi(150, "options_150.ppm");
    MenuSystem_select(ms);
    run(2);
    checkUi(175, "options_175.ppm");
    MenuSystem_select(ms);
    assert(Settings_hudScale() == 200);
    run(1);
    capture("options.ppm");
    checkUi(200, "options_200.ppm");
    checkAbout("about_ru.ppm");
    ms->selectedIndex = rows-1;
    MenuSystem_select(ms);
    run(2);
    checkUi(100, "options_100.ppm");
    for (int i=0; i<4; i++) MenuSystem_select(ms);
    assert(Settings_hudScale() == 200);
    MenuSystem_setMenu(ms, 3);
    run(2);
    capture("main_200.ppm");
    Canvas_handleMenuEvents(app->canvas, AVK_3);
    for(int i=0; i<3; i++) Canvas_handleMenuEvents(app->canvas, AVK_6);
    assert(ms->menu == 200);
    ms->selectedIndex = 3;
    MenuSystem_activateItem(ms);
    assert(ms->menu == 201 && ms->numItems > 16);
    ms->selectedIndex = 16;
    run(1);
    capture("maps.ppm");
    MenuSystem_activateItem(ms);
    run(15);
    assert(CustomMaps_active() && app->render->numNodes > 0);
    capture("n80.ppm");
    checkUi(200, "n80_200.ppm");
    gameScale(100, "n80_100.ppm");
    gameScale(150, "n80_150.ppm");
    screen(240,320);
    gameScale(100, "portrait_100.ppm");
    gameScale(125, "portrait_125.ppm");
    screen(320,240);
    gameScale(150, "landscape_150.ppm");
    screen(352,416);
    gameScale(200, "n80_restored.ppm");
    for (int i=0; i<5; i++) {
        screen(240,320);
        assert(Settings_hudScale() == 125);
        capture("portrait.ppm");
        screen(320,240);
        assert(Settings_hudScale() == 150);
        capture("landscape.ppm");
        screen(416,352);
        screen(352,416);
        assert(Settings_hudScale() == 200);
    }
    Canvas_showDialogText0(app->canvas, NULL, 0x46, 2, 0);
    assert(app->canvas->state == 7);
    run(2);
    capture("dialog_200.ppm");
    screen(240,320);
    screen(320,240);
    capture("dialog_landscape.ppm");
    assert(app->canvas->state == 7);
    Applet_HandleEvent(app, EVT_APP_STOP, 0, 0);
    App_destroy(app);
    Brew_initScreen(352,416);
    app = App_create(352,416);
    assert(app && oe_ru_active() && Settings_hudScale() == 200);
    App_destroy(app);
    Plat_shutdown();
    Brew_shutdown();
    puts("PASS - languages, scaled fonts and soft keys, HUD, custom map, screen rotation, dialog and saved settings");
    return 0;
}
