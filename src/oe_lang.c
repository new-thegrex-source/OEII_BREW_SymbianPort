/* Optional Russian BREW resources built by tools/build_russian.py. */
#include "oe_lang.h"
#include "oe_zip.h"
#include "game/core_local.h"

enum { LABEL_COUNT = 7, MOD_COUNT = 9, GLYPHS = 66 };
static const char *const keys[LABEL_COUNT] = {
	"language", "russian", "english", "back", "original", "select", "hud"
};
static const char *const english[LABEL_COUNT] = {
	"Language", "Russian", "English", "Back", "Original", "Select language", "HUD scale"
};
static const uint32_t modIds[MOD_COUNT] = {
	0x4643c, 0x46440, 0x46444, 0x46448, 0x4644c, 0x46450, 0x46454, 0x46458, 0x470d8
};
static const int ids[] = {1002, 3011, 3012};
static const char *const files[] = {"strings.bin", "Font.bmp", "Font_LG.bmp"};
static struct {
	int active;
	uint8_t *data[3], *labels;
	int size[3];
	const char *text[LABEL_COUNT + MOD_COUNT];
} ru;

static int validFont(const uint8_t *p, int size, int w, int h)
{
	int start, colors;
	if (size < 54 || p[0] != 'B' || p[1] != 'M' || core_le32(p + 14) != 40 ||
	    core_le32(p + 18) != w || core_le32(p + 22) != h ||
	    core_le16(p + 28) != 8 || core_le32(p + 30) != 0)
		return 0;
	start = core_le32(p + 10);
	colors = core_le32(p + 46);
	if (!colors)
		colors = 256;
	return colors > 0 && colors <= 256 && start >= 54 + colors * 4 && start <= size - w*h;
}

/* The original engine trusts each group index, signed 16-bit string offset,
 * and the comma-separated companion barks. Check them before overriding BAR. */
static int validStrings(const uint8_t *p, int size)
{
	const uint8_t *en = Brew_loadResource(1002, NULL);
	if (!en || size < 88 || core_le32(p) != 21 || core_le32(p + 4) != 84 ||
	    core_le32(p + 84) != size - 4)
		return 0;
	for (int g = 0; g < 20; g++) {
		int a = core_le32(p + 4 + 4*g);
		int b = core_le32(p + 8 + 4*g);
		int i = core_le32(en + 4 + 4*g);
		int end = core_le32(en + 8 + 4*g);
		if (b <= a || b > size - 4 || b - a > 32767 || p[b + 3] != 0)
			return 0;
		while (a < b && i < end) {
			const char *s = (const char *)p + 4 + a;
			const char *orig = (const char *)en + 4 + i;
			int n = (int)strlen(s);
			if ((!*s != !*orig) || (n && s[n-1] == '\\') || strchr(s, '\r') || strchr(s, '\t'))
				return 0;
			if (g == 19) {
				int commas = 0;
				for (int k = 0; k < n; k++)
					commas += s[k] == ',';
				if (!commas || commas > 20)
					return 0;
			}
			a += n + 1;
			i += (int)strlen(orig) + 1;
		}
		if (a != b || i != end)
			return 0;
	}
	return 1;
}

static int readLabels(void)
{
	int size, pos = 4 + GLYPHS;
	ru.labels = oe_zip_read("russian.zip", "labels.bin", &size);
	if (!ru.labels || size <= pos || memcmp(ru.labels, "OER1", 4))
		return 0;
	for (int i = 4; i < pos; i++)
		if (ru.labels[i] < 33 || ru.labels[i] >= 0xc0)
			return 0;
	for (int i = 0; i < LABEL_COUNT + MOD_COUNT; i++) {
		if (pos >= size || !ru.labels[pos])
			return 0;
		ru.text[i] = (const char *)ru.labels + pos;
		pos += (int)strlen(ru.text[i]) + 1; /* oe_zip_read appends a spare NUL */
	}
	return pos == size;
}

static const char *modLabel(uint32_t off)
{
	if (ru.active)
		for (int i = 0; i < MOD_COUNT; i++)
			if (off == modIds[i])
				return ru.text[LABEL_COUNT + i];
	return NULL;
}

void oe_ru_close(void)
{
	g_mod.translate = NULL;
	for (int i = 0; i < 3; i++)
		free(ru.data[i]);
	free(ru.labels);
	memset(&ru, 0, sizeof(ru));
}

void oe_ru_open(void)
{
	oe_ru_close();
	if (readLabels()) {
		for (int i = 0; i < 3; i++)
			ru.data[i] = oe_zip_read("russian.zip", files[i], &ru.size[i]);
		if (validStrings(ru.data[0], ru.size[0]) &&
		    validFont(ru.data[1], ru.size[1], 144, 120) &&
		    validFont(ru.data[2], ru.size[2], 208, 170)) {
			g_mod.translate = modLabel;
			return;
		}
	}
	oe_ru_close();
}

int oe_ru_available(void) { return ru.labels != NULL; }
int oe_ru_active(void) { return ru.active; }

const unsigned char *oe_ru_resource(int id, size_t *size)
{
	/* Native Latin pixels are identical. Keep the extra rows for language
	 * selection and custom map names even with English game text. */
	if (ru.labels)
		for (int i = ru.active ? 0 : 1; i < 3; i++)
			if (id == ids[i]) {
				*size = (size_t)ru.size[i];
				return ru.data[i];
			}
	return NULL;
}

const char *oe_ru_label(const char *key)
{
	for (int i = 0; i < LABEL_COUNT; i++)
		if (strcmp(key, keys[i]) == 0)
			return ru.labels ? ru.text[i] : english[i];
	return "";
}

unsigned char oe_ru_glyph(unsigned int codepoint)
{
	if (codepoint >= 32 && codepoint <= 126)
		return (uint8_t)codepoint;
	if (ru.labels) {
		if (codepoint >= 0x410 && codepoint <= 0x44f)
			return ru.labels[4 + codepoint - 0x410];
		if (codepoint == 0x401 || codepoint == 0x451)
			return ru.labels[4 + (codepoint == 0x401 ? 64 : 65)];
	}
	return '?';
}

unsigned char oe_ru_upper(unsigned char glyph)
{
	if (glyph >= 'a' && glyph <= 'z')
		return glyph - 32;
	if (ru.labels && glyph >= 0x91 && glyph < 0xc0) {
		const uint8_t *map = ru.labels + 4;
		if (glyph == map[65])
			return map[64];
		for (int i = 32; i < 64; i++)
			if (glyph == map[i])
				return map[i - 32];
	}
	return glyph;
}

static void replaceName(Canvas *cv, String *name, int group, int idx)
{
	if (idx >= 0) {
		String_setLength(name, 0);
		Text_getString(cv, group, idx, name);
	}
}

/* 0x3dd98, 0x2a838 and 0x7ca4 copy strings at startup or map load. Rebind
 * them in place so live entities keep the same pointers and named entities
 * still save by their original string index after a language switch. */
static int refreshText(Applet *app)
{
	Canvas *cv = app->canvas;
	Game *game = app->game;
	int group = cv->mapStringGroup;
	int haveMap = group >= 0 && group < 20 && cv->strData[group] != NULL;
	int mapName = haveMap ? Text_findString(cv, group, &app->render->mapName) : -1;
	int16_t names[sizeof(game->entities) / sizeof(game->entities[0])];
	int oneShot = app->hud->barks[11].chance;
	for (int i = 0; i < game->numEntities; i++) {
		Entity *e = &game->entities[i];
		names[i] = -1;
		if (e->def && e->name.len) {
			if (String_equals_40fc(&e->name, &e->def->name))
				names[i] = -2;
			else if (e->info & 0x1000000)
				names[i] = (int16_t)Text_findString(cv, 0, &e->name);
			else if (haveMap)
				names[i] = (int16_t)Text_findString(cv, group, &e->name);
		}
	}
	for (int i = 0; i < 20; i++)
		if (cv->strData[i] && !Text_loadStringGroup(cv, i))
			return 0;
	EntityDefManager_shutdown(app->entityDefs);
	if (!EntityDef_startup(app->entityDefs))
		return 0;
	for (int i = 0; i < game->numEntities; i++) {
		Entity *e = &game->entities[i];
		if (names[i] == -2)
			String_assign(&e->name, &e->def->name);
		else
			replaceName(cv, &e->name, e->info & 0x1000000 ? 0 : group, names[i]);
	}
	replaceName(cv, &app->render->mapName, group, mapName);
	for (int i = 0; i < 12; i++)
		for (int j = 0; j < 20; j++)
			String_release(&app->hud->barks[i].strings[j]);
	if (!Combat_loadQuips(app->hud))
		return 0;
	app->hud->barks[11].chance = oneShot;
	return 1;
}

int oe_ru_set(int useRussian)
{
	if (useRussian && !ru.labels)
		return 0;
	if (!!useRussian != ru.active) {
		ru.active = !!useRussian;
		if (g_app && g_app->canvas && g_app->canvas->strData[0])
			return refreshText(g_app);
	}
	return 1;
}
