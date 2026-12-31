// Start before the point. Each copy inherits the same baseline in memory.
// A reader of the pipe gets a fresh sample, even after a long pause.
#include <fcntl.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

static double seconds(clockid_t clock)
{
    struct timespec t;
    if (clock_gettime(clock, &t)) {
        perror("clock_gettime");
        exit(1);
    }
    return t.tv_sec + t.tv_nsec / 1e9;
}

int main(void)
{
    signal(SIGPIPE, SIG_IGN);
    double previous = seconds(CLOCK_REALTIME) - seconds(CLOCK_MONOTONIC);
    double first = previous, largest = 0;
    for (;;) {
        double wall = seconds(CLOCK_REALTIME);
        double mono = seconds(CLOCK_MONOTONIC);
        double offset = wall - mono;
        if (fabs(offset - previous) > fabs(largest))
            largest = offset - previous;
        previous = offset;
        int fd = open("/run/clock.pipe", O_WRONLY | O_NONBLOCK);
        if (fd >= 0) {
            dprintf(fd, "%.6f %.6f %.6f %.6f\n", wall, mono, offset - first, largest);
            close(fd);
        }
        usleep(20000);
    }
}
