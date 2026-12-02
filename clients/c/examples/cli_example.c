/* Plain C demo (no LVGL): configure the scanner and print scans. */
#include <poll.h>
#include <stdio.h>
#include "gm69_client.h"

static void on_scan(const char *data, size_t len, void *u)
{
    (void)u;
    printf("SCAN (%zu bytes): %s\n", len, data);
    fflush(stdout);
}

int main(int argc, char **argv)
{
    gm69_client_t *c = gm69_client_connect(argc > 1 ? argv[1] : GM69_DEFAULT_SOCKET);
    if (!c) { perror("connect gm69d"); return 1; }
    gm69_client_on_scan(c, on_scan, NULL);

    char res[512];
    if (gm69_set_scan_mode(c, "command") != GM69_OK) return 1;
    if (gm69_client_call(c, "get_settings", NULL, res, sizeof res, 2000) == GM69_OK)
        printf("settings: %s\n", res);
    if (gm69_client_call(c, "set_scan_mode", "{\"mode\":\"bogus\"}", res, sizeof res, 2000) == GM69_ERR_REMOTE)
        printf("expected error: %s\n", res);
    gm69_trigger_scan(c);

    for (int i = 0; i < (argc > 2 ? 1 : 1000000); i++) {   /* argv[2]: run once (tests) */
        struct pollfd p = {gm69_client_fd(c), POLLIN, 0};
        poll(&p, 1, 500);
        if (gm69_client_poll(c) == GM69_ERR_IO) break;
    }
    gm69_client_close(c);
    return 0;
}
