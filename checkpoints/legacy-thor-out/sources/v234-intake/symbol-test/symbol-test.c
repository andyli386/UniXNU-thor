
#include <mach-o/loader.h>
#include <mach-o/nlist.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define _mh_execute_header host_image.header
static struct { struct mach_header_64 header; unsigned char rest[(1u << 27) - 32]; } host_image;
static uint64_t THOR_TEXT_BASE;
static uint64_t vm_kernel_stext, vm_kernel_etext;
typedef uintptr_t vm_offset_t;
#define kvtophys(p) ((uint64_t)(uintptr_t)(p))
#define kalloc_data(size, flags) calloc(1, size)
#define Z_WAITOK 1
#define Z_ZERO 2
#define THOR_WITNESS_SYMBOLS_MAX 131072u
#define THOR_WITNESS_FUNCTIONS_MAX 65536u
struct thor_witness_symbol { uint64_t address; const char *name; };
static struct thor_witness_symbol *thor_witness_symbols;
static unsigned thor_witness_symbol_count;
static uint64_t thor_witness_function_start[THOR_WITNESS_FUNCTIONS_MAX];
static unsigned thor_witness_function_count;
static void thor_witness_symbols_load(void);
static void thor_witness_describe(uint64_t address, char *out, size_t capacity);
/* ======================= symbols ======================= */

static int
thor_witness_symbol_order(const void *a, const void *b)
{
	const uint64_t x = ((const struct thor_witness_symbol *)a)->address, y = ((const struct thor_witness_symbol *)b)->address;
	return x < y ? -1 : x > y;
}

/* The stripped image that boots keeps LC_SYMTAB in __LINKEDIT.  Index every named symbol by address. */
static void
thor_witness_symbols_load(void)
{
	const struct mach_header_64 *header = (const struct mach_header_64 *)&_mh_execute_header;
	const struct load_command *command = (const struct load_command *)(const void *)(header + 1);
	const struct segment_command_64 *linkedit = NULL;
	const struct symtab_command *symtab = NULL;
	const struct nlist_64 *entries;
	const char *strings;
	struct thor_witness_symbol *table;
	uint64_t delta;
	uint32_t i;
	if (header->magic != MH_MAGIC_64) {
		return;
	}
	for (i = 0; i < header->ncmds; i++, command = (const struct load_command *)(const void *)((const char *)command + command->cmdsize)) {
		if (command->cmd == LC_SEGMENT_64 && !strncmp(((const struct segment_command_64 *)(const void *)command)->segname, SEG_LINKEDIT, 16)) {
			linkedit = (const struct segment_command_64 *)(const void *)command;
		} else if (command->cmd == LC_SYMTAB) {
			symtab = (const struct symtab_command *)(const void *)command;
		}
	}
	if (!linkedit) {
		return;
	}
	delta = (uint64_t)(const void *)header;   /* host: file offsets count from the header */
	/* Function starts: ULEB128 distances from the first byte of __TEXT. */
	command = (const struct load_command *)(const void *)(header + 1);
	for (i = 0; i < header->ncmds && !thor_witness_function_count; i++, command = (const struct load_command *)(const void *)((const char *)command + command->cmdsize)) {
		if (command->cmd != LC_FUNCTION_STARTS) {
			continue;
		}
		{
			const struct linkedit_data_command *starts = (const struct linkedit_data_command *)(const void *)command;
			const uint8_t *at = (const uint8_t *)(uintptr_t)(starts->dataoff + delta), *end = at + starts->datasize;
			uint64_t address = THOR_TEXT_BASE;   /* the distances count from the first byte of __TEXT */
			while (at < end && *at && thor_witness_function_count < THOR_WITNESS_FUNCTIONS_MAX) {
				uint64_t value = 0;
				unsigned shift = 0, done;
				do {
					const uint8_t byte = *at++;
					value |= (uint64_t)(byte & 0x7f) << shift;
					shift += 7;
					done = !(byte & 0x80);
				} while (!done);
				address += value;
				thor_witness_function_start[thor_witness_function_count++] = address;
			}
		}
	}
	if (!symtab || !symtab->nsyms) {
		return;
	}
	entries = (const struct nlist_64 *)(uintptr_t)(symtab->symoff + delta);
	strings = (const char *)(uintptr_t)(symtab->stroff + delta);
	if (!kvtophys((vm_offset_t)entries) || !kvtophys((vm_offset_t)strings)) {
		printf("THOR WITNESS V234: the kernel symbol table is not mapped\n");
		return;
	}
	table = kalloc_data(THOR_WITNESS_SYMBOLS_MAX * sizeof *table, Z_WAITOK | Z_ZERO);
	if (!table) {
		return;
	}
	for (i = 0; i < symtab->nsyms && thor_witness_symbol_count < THOR_WITNESS_SYMBOLS_MAX; i++) {
		const struct nlist_64 *entry = &entries[i];
		const uint8_t kind = entry->n_type & N_TYPE;
		if ((kind != N_SECT && kind != N_ABS) || !entry->n_value || !entry->n_un.n_strx ||
		    entry->n_un.n_strx >= symtab->strsize) {
			continue;
		}
		table[thor_witness_symbol_count].address = entry->n_value;
		table[thor_witness_symbol_count].name = strings + entry->n_un.n_strx;
		thor_witness_symbol_count++;
	}
	qsort(table, thor_witness_symbol_count, sizeof *table, thor_witness_symbol_order);
	thor_witness_symbols = table;
}

/* The first byte of the function that contains `address` (0 when unknown), and the distance. */
static uint64_t
thor_witness_function(uint64_t address, uint64_t *offset)
{
	size_t low = 0, high = thor_witness_function_count;
	while (low < high) {                    /* after the loop `low` is the first start above `address` */
		const size_t middle = low + (high - low) / 2;
		if (thor_witness_function_start[middle] <= address) {
			low = middle + 1;
		} else {
			high = middle;
		}
	}
	if (!low) {
		return 0;
	}
	*offset = address - thor_witness_function_start[low - 1];
	return thor_witness_function_start[low - 1];
}

/* The name of the symbol that sits exactly at `start`; NULL when it has none. */
static const char *
thor_witness_symbol_at(uint64_t start)
{
	size_t low = 0, high = thor_witness_symbol_count;
	while (low < high) {
		const size_t middle = low + (high - low) / 2;
		if (thor_witness_symbols[middle].address < start) {
			low = middle + 1;
		} else {
			high = middle;
		}
	}
	if (low < thor_witness_symbol_count && thor_witness_symbols[low].address == start) {
		return thor_witness_symbols[low].name;
	}
	return NULL;
}

/* "name+0x278" for an address inside a function whose first byte has a symbol, otherwise
 * "sub_<function start>+0x278".  Without the function table it falls back to the nearest symbol. */
static void
thor_witness_describe(uint64_t address, char *out, size_t capacity)
{
	uint64_t offset = 0;
	const char *name = NULL;
	if (address < vm_kernel_stext || address >= vm_kernel_etext) {
		snprintf(out, capacity, "%llx (outside the kernel text %llx..%llx)", (unsigned long long)address,
		    (unsigned long long)vm_kernel_stext, (unsigned long long)vm_kernel_etext);
		return;
	}
	if (thor_witness_function_count) {
		const uint64_t start = thor_witness_function(address, &offset);
		if (!start) {
			snprintf(out, capacity, "%llx (before the first function)", (unsigned long long)address);
			return;
		}
		name = thor_witness_symbol_at(start);
		if (name) {
			snprintf(out, capacity, "%s+%llx", name, (unsigned long long)offset);
		} else {
			snprintf(out, capacity, "sub_%llx+%llx", (unsigned long long)start, (unsigned long long)offset);
		}
	} else if (thor_witness_symbols) {
		size_t low = 0, high = thor_witness_symbol_count;
		while (low < high) {
			const size_t middle = low + (high - low) / 2;
			if (thor_witness_symbols[middle].address <= address) {
				low = middle + 1;
			} else {
				high = middle;
			}
		}
		if (low) {
			snprintf(out, capacity, "%s?+%llx", thor_witness_symbols[low - 1].name,
			    (unsigned long long)(address - thor_witness_symbols[low - 1].address));
			return;
		}
		snprintf(out, capacity, "%llx (no symbol)", (unsigned long long)address);
		return;
	} else {
		snprintf(out, capacity, "%llx (no symbol index)", (unsigned long long)address);
	}
}


static void thor_witness_symbols_load(void);
int main(int argc, char **argv)
{
	FILE *f = fopen(argv[1], "rb");
	size_t n = fread(&host_image, 1, sizeof host_image, f);
	(void)n;
	{
		const struct mach_header_64 *h = &host_image.header;
		const struct load_command *c = (const struct load_command *)(h + 1);
		for (uint32_t i = 0; i < h->ncmds; i++, c = (const struct load_command *)((const char *)c + c->cmdsize)) {
			if (c->cmd == LC_SEGMENT_64 && !strncmp(((const struct segment_command_64 *)c)->segname, "__TEXT", 16)) {
				THOR_TEXT_BASE = ((const struct segment_command_64 *)c)->vmaddr;
			} else if (c->cmd == LC_SEGMENT_64 && !strncmp(((const struct segment_command_64 *)c)->segname, "__TEXT_EXEC", 16)) {
				vm_kernel_stext = ((const struct segment_command_64 *)c)->vmaddr;
				vm_kernel_etext = vm_kernel_stext + ((const struct segment_command_64 *)c)->vmsize;
			}
		}
	}
	thor_witness_symbols_load();
	printf("%u functions, %u symbols indexed\n", thor_witness_function_count, thor_witness_symbol_count);
	for (int i = 2; i < argc; i++) {
		char text[160];
		uint64_t address = strtoull(argv[i], NULL, 16);
		thor_witness_describe(address, text, sizeof text);
		printf("  %#llx -> %s\n", (unsigned long long)address, text);
	}
	return 0;
}
