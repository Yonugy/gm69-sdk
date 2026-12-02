/*
 * Integrating gm69_client into an LVGL (Linux fbdev/DRM/SDL) app.
 * Only the scanner-related parts are shown; plug into your existing main().
 */
#include "lvgl.h"
#include "gm69_client.h"

static gm69_client_t *scanner;
static lv_obj_t *barcode_label;
static lv_obj_t *status_label;

/* Runs on the LVGL thread (called from gm69_client_poll inside the timer) */
static void on_scan(const char *data, size_t len, void *user)
{
    (void)len; (void)user;
    lv_label_set_text(barcode_label, data);
}

static void on_status(int connected, void *user)
{
    (void)user;
    lv_label_set_text(status_label, connected ? "Scanner: connected" : "Scanner: unplugged");
}

static void scanner_timer_cb(lv_timer_t *t)
{
    (void)t;
    if (!scanner) {                                 /* (re)connect to the daemon */
        scanner = gm69_client_connect(GM69_DEFAULT_SOCKET);
        if (!scanner) return;
        gm69_client_on_scan(scanner, on_scan, NULL);
        gm69_client_on_status(scanner, on_status, NULL);
    }
    if (gm69_client_poll(scanner) == GM69_ERR_IO) { /* daemon restarted */
        gm69_client_close(scanner);
        scanner = NULL;
    }
}

static void scan_btn_cb(lv_event_t *e)
{
    (void)e;
    if (scanner) gm69_trigger_scan(scanner);        /* scanner must be in "command" mode */
}

void scanner_ui_init(lv_obj_t *parent)
{
    barcode_label = lv_label_create(parent);
    lv_label_set_text(barcode_label, "Scan a barcode...");
    lv_obj_align(barcode_label, LV_ALIGN_CENTER, 0, -20);

    status_label = lv_label_create(parent);
    lv_obj_align(status_label, LV_ALIGN_TOP_MID, 0, 10);

    lv_obj_t *btn = lv_button_create(parent);       /* lv_btn_create on LVGL v8 */
    lv_obj_align(btn, LV_ALIGN_CENTER, 0, 40);
    lv_obj_add_event_cb(btn, scan_btn_cb, LV_EVENT_CLICKED, NULL);
    lv_label_set_text(lv_label_create(btn), "Scan");

    lv_timer_create(scanner_timer_cb, 20, NULL);    /* 20 ms poll, non-blocking */
}
