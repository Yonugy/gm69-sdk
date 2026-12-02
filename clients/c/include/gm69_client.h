/*
 * gm69_client - tiny C client for the gm69d bridge daemon.
 *
 * No dependencies, no threads. Designed for single-threaded GUI loops (LVGL):
 * call gm69_client_poll() from an lv_timer and scan callbacks run on the LVGL
 * thread, so it is safe to touch widgets inside them.
 */
#ifndef GM69_CLIENT_H
#define GM69_CLIENT_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GM69_DEFAULT_SOCKET "/run/gm69/gm69.sock"

enum {
    GM69_OK          =  0,
    GM69_ERR_IO      = -1,  /* socket error / daemon gone: reconnect */
    GM69_ERR_TIMEOUT = -2,
    GM69_ERR_REMOTE  = -3,  /* daemon returned an error; message in result buffer */
    GM69_ERR_ARG     = -4,
};

typedef struct gm69_client gm69_client_t;

/* data is NUL-terminated for convenience; len excludes the NUL */
typedef void (*gm69_scan_cb_t)(const char *data, size_t len, void *user);
typedef void (*gm69_status_cb_t)(int scanner_connected, void *user);

gm69_client_t *gm69_client_connect(const char *socket_path); /* NULL on failure */
void gm69_client_close(gm69_client_t *c);
int  gm69_client_fd(const gm69_client_t *c);                 /* for select()/epoll */

void gm69_client_on_scan(gm69_client_t *c, gm69_scan_cb_t cb, void *user);
void gm69_client_on_status(gm69_client_t *c, gm69_status_cb_t cb, void *user);

/* Non-blocking: reads what is available and dispatches events.
 * Returns number of events dispatched, or GM69_ERR_IO if the daemon went away. */
int gm69_client_poll(gm69_client_t *c);

/* Blocking RPC. params_json may be NULL ("{}"). On GM69_OK, result holds the raw
 * JSON result (e.g. "null", "\"continuous\"", "{...}"); on GM69_ERR_REMOTE it holds
 * the error message. Events arriving meanwhile are still dispatched. */
int gm69_client_call(gm69_client_t *c, const char *method, const char *params_json,
                     char *result, size_t result_size, int timeout_ms);

/* Convenience wrappers (mode: "manual" | "command" | "continuous" | "sensing") */
int gm69_set_scan_mode(gm69_client_t *c, const char *mode);
int gm69_set_buzzer(gm69_client_t *c, int enabled);
int gm69_trigger_scan(gm69_client_t *c);
int gm69_save_settings(gm69_client_t *c);

#ifdef __cplusplus
}
#endif
#endif /* GM69_CLIENT_H */
