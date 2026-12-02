#include "gm69_client.h"

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define RX_SIZE 16384

struct gm69_client {
    int fd;
    char rx[RX_SIZE];
    size_t rx_len;
    unsigned next_id;
    gm69_scan_cb_t scan_cb;
    void *scan_user;
    gm69_status_cb_t status_cb;
    void *status_user;
    /* pending call */
    unsigned want_id;
    int got;            /* 0 none, 1 result, 2 error */
    char *res;
    size_t res_size;
};

/* ---------- minimal JSON helpers (server output is compact & ASCII) ---------- */

/* Decode the JSON string starting right after its opening quote. */
static size_t json_unescape(const char *s, char *out, size_t out_size)
{
    size_t n = 0;
    while (*s && *s != '"') {
        char ch = *s++;
        if (ch == '\\' && *s) {
            char e = *s++;
            switch (e) {
            case 'n': ch = '\n'; break;
            case 'r': ch = '\r'; break;
            case 't': ch = '\t'; break;
            case 'b': ch = '\b'; break;
            case 'f': ch = '\f'; break;
            case 'u': {
                unsigned v = 0;
                for (int i = 0; i < 4 && *s; i++, s++) {
                    char h = *s;
                    v = v * 16 + (h <= '9' ? h - '0' : (h | 0x20) - 'a' + 10);
                }
                ch = v <= 0xFF ? (char)v : '?'; /* server sends latin-1 bytes */
                break;
            }
            default: ch = e; break; /* \" \\ \/ */
            }
        }
        if (n + 1 < out_size) out[n++] = ch;
    }
    if (out_size) out[n] = '\0';
    return n;
}

static void dispatch_line(gm69_client_t *c, char *line, int *events)
{
    if (strncmp(line, "{\"event\":\"scan\"", 15) == 0) {
        const char *d = strstr(line, ",\"data\":\"");
        if (d && c->scan_cb) {
            char buf[4096];
            size_t n = json_unescape(d + 9, buf, sizeof buf);
            c->scan_cb(buf, n, c->scan_user);
        }
        (*events)++;
    } else if (strncmp(line, "{\"event\":\"status\"", 17) == 0) {
        if (c->status_cb) c->status_cb(strstr(line, "\"connected\":true") != NULL, c->status_user);
        (*events)++;
    } else if (strncmp(line, "{\"id\":", 6) == 0) {
        unsigned id = (unsigned)strtoul(line + 6, NULL, 10);
        if (id != c->want_id || !c->res) return;
        char *r = strstr(line, ",\"result\":");
        if (r) {               /* result is the last key: copy up to the final '}' */
            r += 10;
            size_t len = strlen(r);
            if (len && r[len - 1] == '}') len--;
            if (len >= c->res_size) len = c->res_size - 1;
            memcpy(c->res, r, len);
            c->res[len] = '\0';
            c->got = 1;
        } else {
            char *m = strstr(line, "\"message\":\"");
            if (m) json_unescape(m + 11, c->res, c->res_size);
            else snprintf(c->res, c->res_size, "unknown error");
            c->got = 2;
        }
    }
}

/* read available bytes; returns events dispatched or GM69_ERR_IO */
static int pump(gm69_client_t *c)
{
    int events = 0;
    for (;;) {
        if (c->rx_len == RX_SIZE) c->rx_len = 0; /* oversized line: drop */
        ssize_t n = read(c->fd, c->rx + c->rx_len, RX_SIZE - c->rx_len);
        if (n == 0) return GM69_ERR_IO;
        if (n < 0) {
            if (errno == EAGAIN || errno == EWOULDBLOCK) break;
            if (errno == EINTR) continue;
            return GM69_ERR_IO;
        }
        c->rx_len += (size_t)n;
        char *start = c->rx, *nl;
        while ((nl = memchr(start, '\n', c->rx_len - (size_t)(start - c->rx)))) {
            *nl = '\0';
            dispatch_line(c, start, &events);
            start = nl + 1;
        }
        c->rx_len -= (size_t)(start - c->rx);
        memmove(c->rx, start, c->rx_len);
    }
    return events;
}

/* ---------- public API ---------- */

gm69_client_t *gm69_client_connect(const char *path)
{
    struct sockaddr_un addr = {.sun_family = AF_UNIX};
    if (!path) path = GM69_DEFAULT_SOCKET;
    if (strlen(path) >= sizeof addr.sun_path) return NULL;
    strcpy(addr.sun_path, path);

    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0) return NULL;
    if (connect(fd, (struct sockaddr *)&addr, sizeof addr) < 0) {
        close(fd);
        return NULL;
    }
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);

    gm69_client_t *c = calloc(1, sizeof *c);
    if (!c) { close(fd); return NULL; }
    c->fd = fd;
    c->next_id = 1;
    return c;
}

void gm69_client_close(gm69_client_t *c)
{
    if (!c) return;
    close(c->fd);
    free(c);
}

int gm69_client_fd(const gm69_client_t *c) { return c ? c->fd : -1; }

void gm69_client_on_scan(gm69_client_t *c, gm69_scan_cb_t cb, void *user)
{
    c->scan_cb = cb;
    c->scan_user = user;
}

void gm69_client_on_status(gm69_client_t *c, gm69_status_cb_t cb, void *user)
{
    c->status_cb = cb;
    c->status_user = user;
}

int gm69_client_poll(gm69_client_t *c)
{
    return c ? pump(c) : GM69_ERR_ARG;
}

static long now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
}

int gm69_client_call(gm69_client_t *c, const char *method, const char *params,
                     char *result, size_t result_size, int timeout_ms)
{
    char scratch[256];
    if (!c || !method) return GM69_ERR_ARG;
    if (!result || !result_size) { result = scratch; result_size = sizeof scratch; }

    char req[1024];
    unsigned id = c->next_id++;
    int len = snprintf(req, sizeof req, "{\"id\":%u,\"method\":\"%s\",\"params\":%s}\n",
                       id, method, params ? params : "{}");
    if (len < 0 || (size_t)len >= sizeof req) return GM69_ERR_ARG;

    for (int off = 0; off < len;) {
        ssize_t n = write(c->fd, req + off, (size_t)(len - off));
        if (n < 0) {
            if (errno == EINTR) continue;
            if (errno == EAGAIN) { struct pollfd p = {c->fd, POLLOUT, 0}; poll(&p, 1, 100); continue; }
            return GM69_ERR_IO;
        }
        off += (int)n;
    }

    c->want_id = id;
    c->got = 0;
    c->res = result;
    c->res_size = result_size;
    long deadline = now_ms() + timeout_ms;
    int rc = GM69_ERR_TIMEOUT;
    for (;;) {
        if (pump(c) == GM69_ERR_IO) { rc = GM69_ERR_IO; break; }
        if (c->got) { rc = c->got == 1 ? GM69_OK : GM69_ERR_REMOTE; break; }
        long left = deadline - now_ms();
        if (left <= 0) break;
        struct pollfd p = {c->fd, POLLIN, 0};
        poll(&p, 1, (int)left);
    }
    c->res = NULL;
    c->want_id = 0;
    return rc;
}

int gm69_set_scan_mode(gm69_client_t *c, const char *mode)
{
    char p[64];
    snprintf(p, sizeof p, "{\"mode\":\"%s\"}", mode);
    return gm69_client_call(c, "set_scan_mode", p, NULL, 0, 2000);
}

int gm69_set_buzzer(gm69_client_t *c, int enabled)
{
    return gm69_client_call(c, "set_buzzer", enabled ? "{\"enabled\":true}" : "{\"enabled\":false}",
                            NULL, 0, 2000);
}

int gm69_trigger_scan(gm69_client_t *c) { return gm69_client_call(c, "trigger_scan", NULL, NULL, 0, 2000); }
int gm69_save_settings(gm69_client_t *c) { return gm69_client_call(c, "save_settings", NULL, NULL, 0, 2000); }
