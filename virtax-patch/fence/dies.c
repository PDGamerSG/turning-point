/* A node that dies in the middle of its work: the program ends by kill -9 right after the DIES_AT-th time it has
 * forced its log to the disk. Loaded with LD_PRELOAD by stage.sh, for the released build and for nothing else. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int of_log(int fd) {
    char link[40], path[512];
    snprintf(link, sizeof link, "/proc/self/fd/%d", fd);
    ssize_t n = readlink(link, path, sizeof path - 1);
    if (n <= 0) return 0;
    path[n] = 0;
    return strstr(path, "/log/") != NULL;
}

static int count;

static int forced(const char *name, int fd) {
    int (*real)(int) = (int (*)(int))dlsym(RTLD_NEXT, name);
    int done = real(fd);
    const char *at = getenv("DIES_AT");
    if (at && of_log(fd) && __atomic_add_fetch(&count, 1, __ATOMIC_SEQ_CST) == atoi(at)) kill(getpid(), SIGKILL);
    return done;
}

int fsync(int fd) { return forced("fsync", fd); }
int fdatasync(int fd) { return forced("fdatasync", fd); }
