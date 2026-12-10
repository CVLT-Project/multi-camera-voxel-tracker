#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <netdb.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

static long long now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (long long)ts.tv_sec * 1000000000LL + (long long)ts.tv_nsec;
}

static const char *env_or(const char *name, const char *fallback)
{
    const char *value = getenv(name);
    return (value && value[0] != '\0') ? value : fallback;
}

static int laser_from_env(void)
{
    const char *value = getenv("GALVO_LASER");
    if (!value || value[0] == '\0')
        return 1;
    if (strcmp(value, "off") == 0 || strcmp(value, "false") == 0 || strcmp(value, "0") == 0)
        return 0;
    return 1;
}

int main(void)
{
    const char *host = env_or("GALVO_HOST", "rp4");
    const char *port = env_or("GALVO_PORT", "9001");

    const char *offset_env = getenv("GALVO_CLOCK_ADJUST_NS");
    long long offset_ns = offset_env ? strtoll(offset_env, NULL, 10) : 0;

    int laser = laser_from_env();
    long long sent_ns = now_ns() + offset_ns;

    char target_json[512];
    snprintf(target_json, sizeof target_json,
             "{\"x\":0.0,\"y\":0.0,\"laser\":%s,\"epoch\":1,\"sent_ns\":%lld}",
             laser ? "true" : "false",
             sent_ns);

    struct addrinfo hints;
    memset(&hints, 0, sizeof hints);
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_DGRAM;

    struct addrinfo *res = NULL;
    int err = getaddrinfo(host, port, &hints, &res);
    if (err != 0) {
        fprintf(stderr, "getaddrinfo: %s\n", gai_strerror(err));
        return 1;
    }

    int fd = socket(res->ai_family, res->ai_socktype, res->ai_protocol);
    if (fd < 0) {
        perror("socket");
        freeaddrinfo(res);
        return 1;
    }

    struct sockaddr_in bind_addr;
    memset(&bind_addr, 0, sizeof bind_addr);
    bind_addr.sin_family = AF_INET;
    bind_addr.sin_addr.s_addr = htonl(INADDR_ANY);
    bind_addr.sin_port = 0;
    if (bind(fd, (struct sockaddr *)&bind_addr, sizeof bind_addr) < 0)
        perror("bind");

    struct timeval recv_timeout = { .tv_sec = 1, .tv_usec = 0 };
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &recv_timeout, sizeof recv_timeout);

    if (sendto(fd, target_json, strlen(target_json), 0, res->ai_addr, res->ai_addrlen) < 0)
        perror("sendto");

    char status[4096];
    ssize_t n = recv(fd, status, sizeof status - 1, 0);
    if (n < 0) {
        perror("recv");
        close(fd);
        freeaddrinfo(res);
        return 1;
    }

    status[n] = '\0';
    printf("%s\n", status);

    close(fd);
    freeaddrinfo(res);
    return 0;
}
