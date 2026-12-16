/* Loose BREW v10 maps. Keep the selected bytes until we leave the custom
 * session: a restart then uses the same BSP even if the file was changed.
 * The engine has fixed-size level and text tables. A custom map substitutes
 * one existing slot only in this session and gets its own save files. */
#include "custom_maps.h"
#include "core_local.h"
#include "oe_lang.h"
#include <stdio.h>
#include <zlib.h>
#if defined(_WIN32) && !defined(__SYMBIAN32__)
#include <io.h>
#else
#include <dirent.h>
#endif

enum { PAGE_BACK = -1, PAGE_NEXT = -2, FILE_FIRST = -3, NAME_LIMIT = 255 };
static char **files;
static int fileCount, fileCapacity, page;
static uint8_t *bsp;
static int bspSize, slot;
static char title[NAME_LIMIT + 1], prefix[16];

static void freeList(void)
{
	for (int i = 0; i < fileCount; ++i)
		free(files[i]);
	free(files);
	files = NULL;
	fileCount = fileCapacity = page = 0;
}

void CustomMaps_clear(void)
{
	freeList();
	free(bsp);
	bsp = NULL;
	slot = bspSize = 0;
}

int CustomMaps_active(void) { return bsp != NULL; }
int CustomMaps_override(int mapId) { return bsp && mapId == slot; }
const char *CustomMaps_savePrefix(void) { return bsp ? prefix : "SD_"; }

static int lower(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }

static int compareNames(const void *pa, const void *pb)
{
	const char *a = *(const char *const *)pa, *b = *(const char *const *)pb;
	while (*a && lower(*a) == lower(*b)) {
		++a;
		++b;
	}
	return lower(*a) - lower(*b);
}

static void addName(const char *name)
{
	size_t n = strlen(name);
	if (n < 5 || n > NAME_LIMIT || name[n-4] != '.' || lower(name[n-3]) != 'b' ||
	    lower(name[n-2]) != 's' || lower(name[n-1]) != 'p' || strpbrk(name, "/\\:"))
		return;
	if (fileCount == fileCapacity) {
		int cap = fileCapacity ? fileCapacity * 2 : 16;
		char **p = realloc(files, cap * sizeof(*p));
		if (!p)
			return;
		files = p;
		fileCapacity = cap;
	}
	char *copy = malloc(n + 1);
	if (copy) {
		memcpy(copy, name, n + 1);
		files[fileCount++] = copy;
	}
}

static void scan(void)
{
	freeList();
#if defined(_WIN32) && !defined(__SYMBIAN32__)
	struct _finddata_t item;
	intptr_t handle = _findfirst(Plat_dataPath("maps/*.bsp"), &item);
	if (handle == -1)
		return;
	do {
		if (!(item.attrib & _A_SUBDIR))
			addName(item.name);
	} while (_findnext(handle, &item) == 0);
	_findclose(handle);
#else
	DIR *dir = opendir(Plat_dataPath("maps"));
	if (!dir)
		return;
	struct dirent *entry;
	while ((entry = readdir(dir)) != NULL) {
#ifdef DT_DIR
		if (entry->d_type == DT_DIR)
			continue;
#endif
		addName(entry->d_name);
	}
	closedir(dir);
#endif
	if (fileCount > 1)
		qsort(files, fileCount, sizeof(*files), compareNames);
}

/* Preserve the native filename for opening and convert only its UI label. */
static void label(char *dst, const char *name)
{
	const uint8_t *s = (const uint8_t *)name;
	while (*s) {
		unsigned c = *s++;
		if ((c == 0xd0 || c == 0xd1) && (*s & 0xc0) == 0x80)
			c = ((c & 31) << 6) | (*s++ & 63);
		else if (c >= 0xc0)
			c += 0x410 - 0xc0; /* CP1251 */
		else if (c == 0xa8 || c == 0xb8)
			c = c == 0xa8 ? 0x401 : 0x451;
		*dst++ = (char)oe_ru_glyph(c);
	}
	*dst = 0;
}

static void addRow(Menu *menu, char *text, int action)
{
	String row, empty;
	String_ctorCStr(&row, text);
	String_ctor(&empty);
	MenuSystem_addItemFull(menu, &row, &empty, 2, action, 0x7f, &empty);
	String_dtor(&empty, 0);
	String_dtor(&row, 0);
}

static int firstRow;

static void appendPage(Menu *menu, MenuSystem *ms)
{
	/* Leave room for both page controls in the fixed-size item array. */
	int perPage = (int)(sizeof(ms->items) / sizeof(ms->items[0])) - firstRow - 2;
	int width = (g_app->canvas->viewRect[2] - 30) / 7;
	int end = (page + 1) * perPage;
	if (page)
		addRow(menu, "<< .bsp", PAGE_BACK);
	for (int i = page * perPage; i < fileCount && i < end; ++i) {
		char text[NAME_LIMIT + 1];
		label(text, files[i]);
		int n = (int)strlen(text);
		if (n > width && width >= 12) {
			int cut = (width - 3) / 2;
			memcpy(text + cut, "...", 3);
			memmove(text + cut + 3, text + n - width + cut + 3, width - cut - 2);
		}
		addRow(menu, text, FILE_FIRST - i);
	}
	if (end < fileCount)
		addRow(menu, ".bsp >>", PAGE_NEXT);
}

void CustomMaps_append(Menu *menu, MenuSystem *ms)
{
	scan();
	firstRow = ms->numItems;
	appendPage(menu, ms);
}

/* Validate the packed layout before leaving the current map. The original
 * resource reader assumes trusted BAR data and refills its buffer unchecked.
 * All indices here are little-endian; no unaligned ARM reads. */
static int u16(const uint8_t *p) { return (uint16_t)core_le16(p); }

static int validTree(const uint8_t *nodes, int count, int lines)
{
	/* Children may come before their parents. Visit each node at most once
	 * to reject cyclic trees and bound recursion in the renderer. */
	uint8_t seen[400] = { 1 };
	int todo[400] = { 0 };
	int used = 1;
	for (int next = 0; next < used; ++next) {
		const uint8_t *node = nodes + 10 * todo[next];
		if (node[4] & 3) {
			for (int j = 6; j <= 8; j += 2) {
				int child = u16(node + j);
				if (child >= count || seen[child])
					return 0;
				seen[child] = 1;
				todo[used++] = child;
			}
		} else if (u16(node + 6) + u16(node + 8) > lines) {
			return 0;
		}
	}
	return 1;
}

static int validate(const uint8_t *p, int size)
{
	const uint8_t *end = p + size;
	if (size < 25 + 2 || *p != 10 || u16(p + 17) >= 1024 || u16(p + 20) >= 1024)
		return 0;
	/* Use the supported BAR's mapping tables without changing the level
	 * currently being rendered. A remap value of 0x7fff means absent. */
	const uint8_t *m = Brew_loadResource(1004, NULL);
	if (!m)
		return 0;
	int nw = core_le32(m), nf = core_le32(m+4), ns = core_le32(m+8);
	int w = core_le32(m+12), f = core_le32(m+16), s = core_le32(m+20);
	const uint8_t *walls = m + 24 + 8 * (nw + nf + ns);
	const uint8_t *flats = walls + 2*w, *sprites = flats + 2*f;
#define WALL_OK(id) ((id) < w && u16(walls + (id)*2) < nw)
#define SPRITE_OK(id) ((id) < s && u16(sprites + (id)*2) < ns)
	int nodes = u16(p + 25);
	p += 27;
	if (!nodes || nodes > 400 || end - p < 10*nodes + 2)
		return 0;
	int lines = u16(p + 10*nodes);
	if (lines > 750 || !validTree(p, nodes, lines))
		return 0;
	p += 10*nodes + 2;
	if (end - p < 10*lines + 4)
		return 0;
	/* Account for the world, two player slots and eight item drops,
	 * which Game_spawnEntities allocates in addition to BSP content. */
	int entities = 11, monsters = 0;
	for (int i = 0; i < lines; ++i, p += 10) {
		if (!WALL_OK(p[4]) || !WALL_OK(p[5]))
			return 0;
		if (EntityDef_findByTile(g_app->entityDefs, p[4] + 0x101))
			++entities;
	}
	int standing = u16(p), placed = u16(p+2);
	p += 4;
	if (standing + placed > 800-56 || end - p < 5*standing + 7*placed + 2)
		return 0;
	for (int i = 0; i < standing + placed; ++i) {
		int tile = i < standing ? p[2] : p[3];
		p += i < standing ? 5 : 7;
		if ((p[-2] & 4) ? !WALL_OK(tile) : !SPRITE_OK(tile))
			return 0;
		if (!(p[-1] & 8)) {
			EntityDef *def = EntityDef_findByTile(g_app->entityDefs, tile + ((p[-2] & 4) ? 0x101 : 0));
			if (def || (p[-2] & 2))
				++entities;
			if (def && def->eType == 2)
				++monsters;
		}
	}
	if (entities > 450 || monsters > 100)
		return 0;
	int events = u16(p);
	p += 2;
	if (events > 400 || end - p < 6*events + 2)
		return 0;
	int commands = u16(p + 6*events);
	const uint8_t *code = p + 6*events + 2;
	if (commands > 1200 || end - code < 9*commands + 512 + 2048)
		return 0;
	int keys = 0;
	for (int i = 0; i < events; ++i) {
		uint32_t ev = (uint32_t)core_le32(p + 2*events + 4*i);
		int first = (ev >> 9) & 2047, n = (ev >> 20) & 127;
		if (u16(p + 2*i) >= 1024 || (int)(ev & 511) >= events || first+n > commands)
			return 0;
		for (int j = first; j < first+n; ++j)
			if (code[9*j] == 0x36 && ++keys > 128)
				return 0;
	}
	for (int i = 0; i < commands; ++i, code += 9) {
		uint32_t arg = (uint32_t)core_le32(code + 1);
		if (*code == 0x22) {
			int tile = arg >> 13;
			if (tile >= 257 ? !WALL_OK(tile - 257) : !SPRITE_OK(tile))
				return 0;
		} else if (*code == 0x19 && !SPRITE_OK((int)(arg >> 10 & 255))) {
			return 0;
		}
	}
#undef WALL_OK
#undef SPRITE_OK
	p = code + 512;
	uint8_t seen[256] = { 0 };
	int unique = 0;
	for (int i = 0; i < 2048; ++i) {
		int id = *p++;
		if (id >= f || u16(flats + 2*id) >= nf || (!seen[id] && ++unique > 16))
			return 0;
		seen[id] = 1;
	}
	/* Some editors append their original BAR resource ID. */
	if (end - p >= 11 && !memcmp(p, "OEBSP", 5)) {
		int id = u16(p + 9);
		if (id >= 2000 && id <= 2006)
			return id - 1999;
	}
	return 1;
}

static int prepare(const char *name)
{
	char path[NAME_LIMIT + 6];
	strcpy(path, "maps/");
	strcat(path, name);
	FILE *fp = fopen(Plat_dataPath(path), "rb");
	if (!fp)
		return 0;
	long size = fseek(fp, 0, SEEK_END) == 0 ? ftell(fp) : -1;
	/* A maximally populated BREW map is under 33 KiB. */
	uint8_t *data = size > 0 && size <= 65536 ? malloc((size_t)size) : NULL;
	int id = 0;
	if (data && !fseek(fp, 0, SEEK_SET) && fread(data, 1, (size_t)size, fp) == (size_t)size)
		id = validate(data, (int)size);
	fclose(fp);
	if (!id) {
		free(data);
		return 0;
	}
	if (strlen(name) == 8 && lower(name[0]) == 'm' && name[1] == '_' &&
	    name[2] == '0' && name[3] >= '1' && name[3] <= '7')
		id = name[3] - '0';
	label(title, name);
	title[strlen(title)-4] = 0;
	CustomMaps_clear();
	slot = id;
	bsp = data;
	bspSize = (int)size;
	App_snprintf(prefix, sizeof(prefix), "B%08lx_", (unsigned long)crc32(0, data, (uInt)size));
	return 1;
}

int CustomMaps_select(MenuSystem *ms, int action)
{
	if (action == PAGE_BACK || action == PAGE_NEXT) {
		page += action == PAGE_NEXT ? 1 : -1;
		ms->numItems = firstRow;
		appendPage(g_app->menu, ms);
		ms->selectedIndex = ms->scrollIndex = firstRow;
		return -1;
	}
	int index = FILE_FIRST - action;
	if ((unsigned)index >= (unsigned)fileCount || !prepare(files[index])) {
		String *row = &ms->items[ms->selectedIndex].text;
		String_setLength(row, 0);
		String_appendCStr_76f0(row, "BSP error");
		return -1;
	}
	Game *game = g_app->game;
	game->automapFlag = game->loadType = game->loadedFromSave = 0;
	game->pendingChangeMap = game->spawnOverride = 0;
	game->skipLevel = 1;
	Canvas_loadMapEx(g_app->canvas, slot, 1);
	return 0;
}

void CustomMaps_open(InputStream *stream, String *name)
{
	InputStream_close(stream);
	stream->data = bsp;
	stream->size = bspSize;
	stream->pos = 0;
	stream->ownsResData = 1; /* InputStream_close releases only the view */
	String_appendCStr_76f0(name, title);
}
