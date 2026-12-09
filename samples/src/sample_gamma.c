/*
 * 长雾样本：正文拆成若干段，运行时逐段解码并写入动态迹。
 * 片段数多于迹环容量（默认 8），用于顶穿裁决对拍。
 * 不把明文 / 关键点写成 C 字符串字面量。
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* "GAM" 0x5A */
static const unsigned char SEG01[] = { 0x1d, 0x1b, 0x17 };
/* "MA-" 0x5A */
static const unsigned char SEG02[] = { 0x17, 0x1b, 0x77 };
/* "REL" 0x5A */
static const unsigned char SEG03[] = { 0x08, 0x1f, 0x16 };
/* "AY:" 0x5A */
static const unsigned char SEG04[] = { 0x1b, 0x03, 0x60 };
/* ":se" 0x5A */
static const unsigned char SEG05[] = { 0x60, 0x29, 0x3f };
/* "cto" 0x5A */
static const unsigned char SEG06[] = { 0x39, 0x2e, 0x35 };
/* "r-n" 0x5A */
static const unsigned char SEG07[] = { 0x28, 0x77, 0x34 };
/* "ine" 0x5A */
static const unsigned char SEG08[] = { 0x33, 0x34, 0x3f };
/* "-ha" 0x5A */
static const unsigned char SEG09[] = { 0x77, 0x32, 0x3b };
/* "ndb" 0x5A */
static const unsigned char SEG10[] = { 0x34, 0x3e, 0x38 };
/* "ook" 0x5A */
static const unsigned char SEG11[] = { 0x35, 0x35, 0x31 };
/* "-v2" 0x5A */
static const unsigned char SEG12[] = { 0x77, 0x2c, 0x68 };

/* "GAMMA-RELAY" 0x5A */
static const unsigned char KP1[] = { 0x1d, 0x1b, 0x17, 0x17, 0x1b, 0x77, 0x08, 0x1f, 0x16, 0x1b, 0x03 };
/* "sector-nine" 0x5A */
static const unsigned char KP2[] = { 0x29, 0x3f, 0x39, 0x2e, 0x35, 0x28, 0x77, 0x34, 0x33, 0x34, 0x3f };

static void dump_stage(const char *stage, const unsigned char *buf, size_t n) {
    const char *path = getenv("FOGLOAD_TRACE");
    if (!path || !getenv("FOGLOAD_DUMP")) return;
    FILE *f = fopen(path, "a");
    if (!f) return;
    fprintf(f, "EVENT stage=%s len=%zu\n", stage, n);
    fputs("HEX ", f);
    for (size_t i = 0; i < n; i++) fprintf(f, "%02x", buf[i]);
    fputc('\n', f);
    fclose(f);
}

static void decode(const unsigned char *enc, size_t n, unsigned char *out) {
    for (size_t i = 0; i < n; i++) out[i] = (unsigned char)(enc[i] ^ 0x5A);
    out[n] = 0;
}

int main(void) {
    unsigned char full[37];
    size_t off = 0;

    unsigned char seg01[sizeof(SEG01) + 1];
    unsigned char seg02[sizeof(SEG02) + 1];
    unsigned char seg03[sizeof(SEG03) + 1];
    unsigned char seg04[sizeof(SEG04) + 1];
    unsigned char seg05[sizeof(SEG05) + 1];
    unsigned char seg06[sizeof(SEG06) + 1];
    unsigned char seg07[sizeof(SEG07) + 1];
    unsigned char seg08[sizeof(SEG08) + 1];
    unsigned char seg09[sizeof(SEG09) + 1];
    unsigned char seg10[sizeof(SEG10) + 1];
    unsigned char seg11[sizeof(SEG11) + 1];
    unsigned char seg12[sizeof(SEG12) + 1];

    decode(SEG01, sizeof(SEG01), seg01);
    dump_stage("chunk_01", seg01, sizeof(SEG01));
    memcpy(full + off, seg01, sizeof(SEG01));
    off += sizeof(SEG01);
    decode(SEG02, sizeof(SEG02), seg02);
    dump_stage("chunk_02", seg02, sizeof(SEG02));
    memcpy(full + off, seg02, sizeof(SEG02));
    off += sizeof(SEG02);
    decode(SEG03, sizeof(SEG03), seg03);
    dump_stage("chunk_03", seg03, sizeof(SEG03));
    memcpy(full + off, seg03, sizeof(SEG03));
    off += sizeof(SEG03);
    decode(SEG04, sizeof(SEG04), seg04);
    dump_stage("chunk_04", seg04, sizeof(SEG04));
    memcpy(full + off, seg04, sizeof(SEG04));
    off += sizeof(SEG04);
    decode(SEG05, sizeof(SEG05), seg05);
    dump_stage("chunk_05", seg05, sizeof(SEG05));
    memcpy(full + off, seg05, sizeof(SEG05));
    off += sizeof(SEG05);
    decode(SEG06, sizeof(SEG06), seg06);
    dump_stage("chunk_06", seg06, sizeof(SEG06));
    memcpy(full + off, seg06, sizeof(SEG06));
    off += sizeof(SEG06);
    decode(SEG07, sizeof(SEG07), seg07);
    dump_stage("chunk_07", seg07, sizeof(SEG07));
    memcpy(full + off, seg07, sizeof(SEG07));
    off += sizeof(SEG07);
    decode(SEG08, sizeof(SEG08), seg08);
    dump_stage("chunk_08", seg08, sizeof(SEG08));
    memcpy(full + off, seg08, sizeof(SEG08));
    off += sizeof(SEG08);
    decode(SEG09, sizeof(SEG09), seg09);
    dump_stage("chunk_09", seg09, sizeof(SEG09));
    memcpy(full + off, seg09, sizeof(SEG09));
    off += sizeof(SEG09);
    decode(SEG10, sizeof(SEG10), seg10);
    dump_stage("chunk_10", seg10, sizeof(SEG10));
    memcpy(full + off, seg10, sizeof(SEG10));
    off += sizeof(SEG10);
    decode(SEG11, sizeof(SEG11), seg11);
    dump_stage("chunk_11", seg11, sizeof(SEG11));
    memcpy(full + off, seg11, sizeof(SEG11));
    off += sizeof(SEG11);
    decode(SEG12, sizeof(SEG12), seg12);
    dump_stage("chunk_12", seg12, sizeof(SEG12));
    memcpy(full + off, seg12, sizeof(SEG12));
    off += sizeof(SEG12);
    full[off] = 0;

    if (getenv("FOGLOAD_DUMP")) {
        const char *path = getenv("FOGLOAD_TRACE");
        if (path) {
            FILE *f = fopen(path, "a");
            if (f) {
                unsigned char k1[sizeof(KP1) + 1];
                unsigned char k2[sizeof(KP2) + 1];
                decode(KP1, sizeof(KP1), k1);
                decode(KP2, sizeof(KP2), k2);
                fputs("PAYLOAD ", f);
                fputs((const char *)full, f);
                fputc('\n', f);
                fputs("KEYPOINT ", f);
                fputs((const char *)k1, f);
                fputc('\n', f);
                fputs("KEYPOINT ", f);
                fputs((const char *)k2, f);
                fputc('\n', f);
                fclose(f);
            }
        }
    }
    puts("sample_gamma:done");
    return 0;
}
