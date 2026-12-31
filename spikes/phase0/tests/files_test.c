/* Native tests of the path policy and of the transfer code, inside FILE_ROOT (a temporary folder, see test_spike.py). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "file_policy.h"
#include "files.h"

#define CHECK(condition) do { if (!(condition)) { printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #condition); exit(1); } } while (0)
#define NRO "/switch/mygame/game.nro"

static u8 buffer[4096];

static void test_projects(void)
{
    CHECK(!file_policy_may_write(NRO) && !file_policy_may_list("/switch/mygame"));
    file_policy_set_projects("..\n/\na/b\n.x\nnx-devlink-spike\nNX-devlink-spike\n\n");
    CHECK(!file_policy_may_write("/switch/a/b.nro") && !file_policy_may_read("/switch/nx-devlink-spike/token.txt"));
    file_policy_set_projects("mygame\r\nsecond\n\nthird");
    CHECK(!file_policy_may_write("/switch/nx-devlink-spike/projects.txt"));
}

static void test_policy(void)
{
    test_projects();
    static const char *const WRITE[] = {NRO, "/switch/SECOND/second_m3.NRO", "/switch/third/third.nro",
        "/switch/nx-devlink-spike/launcher.nro", "/atmosphere/contents/00FF00004E58444C/exefs.nsp"};
    static const char *const NO_WRITE[] = {"", "/", "switch/mygame/game.nro", "/switch/mygame/../secondx/a.nro", "/switch/mygame/./a.nro",
        "/switch/mygame//a.nro", "/switch/mygame\\a.nro", "/switch/mygame/a.nro.", "/switch/mygame/a.nro ", "/switch/mygame/.nro",
        "/switch/mygame/second.ini", "/switch/second/userdata/save.package", "/switch/other/a.nro", "/switch/a.nro", "/hbmenu.nro",
        "/switch/mygamex/a.nro", "/switch/nx-devlink-spike/token.txt", "/atmosphere/contents/0100000000001000/exefs.nsp",
        "/atmosphere/contents/00FF00004E58444C/flags/boot2.flag", "/switch/mygame/a:b.nro", "/switch/mygame/a\n.nro"};
    static const char *const READ[] = {"/switch/mygame/logs/a.log", "/switch/second/userdata/second.log", "/switch/second/second.ini",
        "/atmosphere/crash_reports/1.log", "/atmosphere/erpt_reports/x", "/switch/nx-devlink-spike/logs/agent.log"};
    static const char *const NO_READ[] = {"/switch/nx-devlink-spike/token.txt", "/switch/prod.keys", "/Nintendo/x.txt",
        "/switch/second/userdata/save.package", "/switch/mygame/../prod.keys", "/switch/mygame/../../a.txt",
        "/atmosphere/config/system_settings.ini", "/switch/nx-devlink-spike/logs/../token.txt"};
    for (size_t i = 0; i < sizeof WRITE / sizeof *WRITE; i++) CHECK(file_policy_may_write(WRITE[i]));
    for (size_t i = 0; i < sizeof NO_WRITE / sizeof *NO_WRITE; i++) CHECK(!file_policy_may_write(NO_WRITE[i]));
    for (size_t i = 0; i < sizeof READ / sizeof *READ; i++) CHECK(file_policy_may_read(READ[i]));
    for (size_t i = 0; i < sizeof NO_READ / sizeof *NO_READ; i++) CHECK(!file_policy_may_read(NO_READ[i]));
    CHECK(file_policy_may_list("/switch/mygame") && file_policy_may_list("/atmosphere/crash_reports"));
    CHECK(!file_policy_may_list("/") && !file_policy_may_list("/switch") && !file_policy_may_list("/switch/mygame/.."));
}

static void expect_file(const char *name, const char *content)
{
    char path[512], found[64] = {0};
    snprintf(path, sizeof path, "%s%s", FILE_ROOT, name);
    FILE *file = fopen(path, "rb");
    CHECK((file != NULL) == (content != NULL));
    if (file == NULL)
        return;
    CHECK(fread(found, 1, sizeof found - 1, file) == strlen(content));
    fclose(file);
    CHECK(strcmp(found, content) == 0);
}

static enum file_status upload(const char *content, const char *hashed)
{
    u8 hash[FILE_HASH_BYTES];
    Sha256Context context;
    size_t size = strlen(content);
    sha256ContextCreate(&context);
    sha256ContextUpdate(&context, hashed, strlen(hashed));
    sha256ContextGetHash(&context, hash);
    CHECK(files_upload_open(NRO) == FILE_OK);
    CHECK(files_upload_block(0, content, 2) == FILE_OK);
    CHECK(files_upload_block(0, content, 2) == FILE_STATE);
    CHECK(files_upload_block(2, content + 2, (u32)size - 2) == FILE_OK);
    return files_upload_commit(size, hash, buffer, sizeof buffer);
}

static void test_upload(void)
{
    u8 hash[FILE_HASH_BYTES] = {0};
    CHECK(files_upload_block(0, "x", 1) == FILE_STATE);
    CHECK(files_upload_commit(0, hash, buffer, sizeof buffer) == FILE_STATE);
    CHECK(files_upload_open("/switch/other/a.nro") == FILE_REFUSED);
    CHECK(upload("first", "first") == FILE_OK);
    expect_file(NRO, "first");
    CHECK(upload("broken", "other!") == FILE_MISMATCH);
    expect_file(NRO, "first");
    expect_file(NRO ".nxdl-part", NULL);
    CHECK(upload("second", "second") == FILE_OK);
    CHECK(upload("third", "third") == FILE_OK);
    expect_file(NRO, "third");
    expect_file(NRO ".nxdl-previous", "second");
    CHECK(files_upload_open(NRO) == FILE_OK);
    files_upload_abort();
    expect_file(NRO, "third");
    expect_file(NRO ".nxdl-part", NULL);
}

/* The old file cannot step aside (a folder has the name of the previous copy): it must stay in place. */
static void test_blocked_replace(void)
{
    unlink(FILE_ROOT NRO ".nxdl-previous");
    CHECK(mkdir(FILE_ROOT NRO ".nxdl-previous", 0755) == 0);
    CHECK(upload("fourth", "fourth") == FILE_IO);
    expect_file(NRO, "third");
    expect_file(NRO ".nxdl-part", NULL);
}

static void test_read_and_list(void)
{
    u32 size = 99;
    FILE *file = fopen(FILE_ROOT "/switch/mygame/a.log", "wb");
    CHECK(file != NULL && fputs("0123456789", file) >= 0 && fclose(file) == 0);
    CHECK(files_read("/switch/mygame/a.log", 4, buffer, 3, &size) == FILE_OK && size == 3 && memcmp(buffer, "456", 3) == 0);
    CHECK(files_read("/switch/mygame/a.log", 10, buffer, 3, &size) == FILE_OK && size == 0);
    CHECK(files_read("/switch/mygame/none.log", 0, buffer, 3, &size) == FILE_IO);
    CHECK(files_read(NRO, 0, buffer, 3, &size) == FILE_REFUSED);
    CHECK(files_list("/switch/mygame", (char *)buffer, sizeof buffer - 1, &size) == FILE_OK);
    buffer[size] = '\0';
    CHECK(strstr((char *)buffer, "f 10 a.log\n") != NULL && strstr((char *)buffer, "f 5 game.nro\n") != NULL);
    CHECK(files_list("/switch/mygame", (char *)buffer, 12, &size) == FILE_OK && size <= 12);
}

int main(void)
{
    test_policy();
    test_upload();
    test_blocked_replace();
    test_read_and_list();
    printf("files_test: ok\n");
    return 0;
}
