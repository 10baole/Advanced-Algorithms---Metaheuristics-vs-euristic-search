
#include <new>
#include <limits.h>

#include <time.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

extern "C" {
static double wall_now();

enum { DIRECTIONS = 8, MAX_ROUNDS = 4096 };
static const int dx[] = {1, 0, -1, 0, 1, -1, -1, 1};
static const int dy[] = {0, 1, 0, -1, 1, 1, -1, -1};
static const double root2 = 1.4142135623730950488;

typedef struct {
    int width, height, size, offset[DIRECTIONS];
    unsigned char *open, *moves, *directions;
    uint32_t *visited, *deposit_run;
    uint16_t *deposit_round;
    double *deposit_value;
    int *path, *best;
    uint32_t stamp, run;
    double deadline;
} Grid;

typedef struct {
    int status, length, completed, evaluations, improved_at;
    uint64_t init_steps, ant_steps, generated;
    double initial, best;
} Result;

static void free_grid(Grid *g) {
    if (!g) return;
    delete[] g->open;
    delete[] g->moves;
    delete[] g->directions;
    delete[] g->visited;
    delete[] g->deposit_run;
    delete[] g->deposit_round;
    delete[] g->deposit_value;
    delete[] g->path;
    delete[] g->best;
    delete g;
}

/* Requested native heap payload shared by all queries on one padded map. */
size_t grid_heap_bytes(const Grid *g) {
    size_t n = (size_t)g->size;
    return sizeof(*g) + n * (sizeof(*g->open) + sizeof(*g->moves) +
        sizeof(*g->directions) + sizeof(*g->visited) + sizeof(*g->path) + sizeof(*g->best))
        + DIRECTIONS * n * (sizeof(*g->deposit_run) + sizeof(*g->deposit_round) +
                             sizeof(*g->deposit_value));
}

void grid_free(Grid *g) { free_grid(g); }

Grid *grid_new(int width, int height, const unsigned char *cells, double budget) {
    const double deadline = wall_now() + budget;
    if (width <= 0 || height <= 0 || width > INT_MAX - 2 || height > INT_MAX - 2 ||
        (width + 2LL) * (height + 2LL) > INT_MAX / DIRECTIONS) return nullptr;
    Grid *g = new (std::nothrow) Grid{};
    if (!g) return NULL;
    g->deadline = deadline;
    g->width = width + 2;
    g->height = height + 2;
    g->size = g->width * g->height;
    size_t n = (size_t)g->size;
    size_t arcs = DIRECTIONS * n;
    g->open = new (std::nothrow) unsigned char[n]{};
    g->moves = new (std::nothrow) unsigned char[n]{};
    g->directions = new (std::nothrow) unsigned char[n];
    g->visited = new (std::nothrow) uint32_t[n]{};
    g->deposit_run = new (std::nothrow) uint32_t[arcs]{};
    g->deposit_round = new (std::nothrow) uint16_t[arcs];
    g->deposit_value = new (std::nothrow) double[arcs];
    g->path = new (std::nothrow) int[n];
    g->best = new (std::nothrow) int[n];
    if (!g->open || !g->moves || !g->directions || !g->visited || !g->deposit_run ||
        !g->deposit_round || !g->deposit_value || !g->path || !g->best) {
        free_grid(g);
        return NULL;
    }
    for (int d = 0; d < DIRECTIONS; ++d)
        g->offset[d] = dx[d] + g->width * dy[d];
    for (int y = 0; y < height; ++y)
        memcpy(g->open + (y + 1) * g->width + 1, cells + y * width, (size_t)width);
    for (int y = 1; y <= height; ++y) {
        if (wall_now() >= deadline) { free_grid(g); return nullptr; }
        for (int x = 1; x <= width; ++x) {
            int u = y * g->width + x;
            if (!g->open[u]) continue;
            for (int d = 0; d < DIRECTIONS; ++d) {
                if (!g->open[u + g->offset[d]]) continue;
                if (d >= 4 && !(g->open[u + dx[d]] && g->open[u + dy[d] * g->width]))
                    continue;
                g->moves[u] |= (unsigned char)(1 << d);
            }
        }
    }
    return g;
}

static unsigned direction(unsigned mask) {
    return (unsigned)__builtin_ctz(mask);
}

static uint32_t next_stamp(Grid *g) {
    if (++g->stamp == 0) {
        memset(g->visited, 0, (size_t)g->size * sizeof(*g->visited));
        ++g->stamp;
    }
    return g->stamp;
}

static double cost(int edges, int diagonals) {
    return (edges - diagonals) + diagonals * root2;
}

/* Problem-specific INITIALIZE. The baseline uses geometric ordering only in this DFS. */
static int initial_path(Grid *g, int start, int goal, Result *out) {
    uint32_t seen = next_stamp(g);
    int gx = goal % g->width, gy = goal / g->width;
    int length = 1, diagonals = 0;
    g->path[0] = start;
    g->visited[start] = seen;
    while (length && g->path[length - 1] != goal) {
        int u = g->path[length - 1];
        int x = u % g->width, y = u / g->width;
        int choice = -1;
        long long best_score = 0;
        if ((out->init_steps & 255) == 0 && wall_now() >= g->deadline) return -3;
        ++out->init_steps;
        for (unsigned mask = g->moves[u]; mask; mask &= mask - 1) {
            unsigned d = direction(mask);
            int v = u + g->offset[d];
            if (g->visited[v] == seen) continue;
            long long a = abs(x + dx[d] - gx), b = abs(y + dy[d] - gy);
            int diagonal_steps = a < b ? a : b;
            long long score = (a + b) * 1000 - diagonal_steps * 586;
            if (choice < 0 || score < best_score) {
                choice = (int)d;
                best_score = score;
            }
        }
        if (choice < 0) {
            --length;
            if (length > 0) diagonals -= g->directions[length] >= 4;
            continue;
        }
        int v = u + g->offset[choice];
        g->visited[v] = seen;
        g->directions[length] = (unsigned char)choice;
        g->path[length++] = v;
        ++out->generated;
        diagonals += choice >= 4;
    }
    if (!length) return 0;
    memcpy(g->best, g->path, (size_t)length * sizeof(*g->best));
    out->initial = out->best = cost(length - 1, diagonals);
    return length;
}

static double uniform(uint64_t *state) {
    uint64_t z = (*state += UINT64_C(0x9e3779b97f4a7c15));
    z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
    return ((z ^ (z >> 31)) >> 11) * 0x1p-53;
}

/* Equivalent to evaporating all trails at each round, including untouched edges. */
static double trail(const Grid *g, int edge, int epoch, double tau0,
                    double floor_value, const double *decay) {
    double value = tau0 * decay[epoch];
    if (g->deposit_run[edge] == g->run)
        value = g->deposit_value[edge] * decay[epoch - g->deposit_round[edge]];
    return value < floor_value ? floor_value : value;
}

static double octile(const Grid *g, int u, int goal) {
    int x = abs(u % g->width - goal % g->width);
    int y = abs(u / g->width - goal / g->width);
    return cost(x > y ? x : y, x < y ? x : y);
}

static double walk(Grid *g, int start, int goal, int epoch, uint64_t *rng,
                   double tau0, double floor_value, const double *decay,
                   int mode, Result *out, int *length_out) {
    uint32_t seen = next_stamp(g);
    int length = 1, diagonals = 0, u = start;
    g->path[0] = start;
    g->visited[start] = seen;
    while (u != goal) {
        if ((out->ant_steps & 255) == 0 && wall_now() >= g->deadline) {
            out->status = -3;
            return INFINITY;
        }
        unsigned choices = 0;
        for (unsigned mask = g->moves[u]; mask; mask &= mask - 1) {
            unsigned d = direction(mask);
            if (g->visited[u + g->offset[d]] != seen) choices |= 1U << d;
        }
        if (!choices) return INFINITY;
        unsigned chosen = direction(choices);
        if (choices & (choices - 1)) {
            double total = 0.0, weight[DIRECTIONS];
            double h = mode == 2 ? octile(g, u, goal) : 0.0;
            for (unsigned mask = choices; mask; mask &= mask - 1) {
                unsigned d = direction(mask);
                weight[d] = trail(g, DIRECTIONS * u + (int)d, epoch, tau0, floor_value, decay);
                if (mode == 2) {
                    double progress = (h - octile(g, u + g->offset[d], goal)) / (d >= 4 ? root2 : 1.0);
                    double eta = 1.5 + 0.5 * fmax(-1.0, fmin(1.0, progress));
                    double square = eta * eta;
                    weight[d] *= square * square;
                }
                total += weight[d]; /* Eq. (1), with alpha = 1 */
            }
            double target = uniform(rng) * total;
            for (unsigned mask = choices; mask; mask &= mask - 1) {
                chosen = direction(mask);
                target -= weight[chosen];
                if (target < 0.0) break;
            }
        }
        u += g->offset[chosen];
        g->path[length++] = u;
        g->visited[u] = seen;
        diagonals += chosen >= 4;
        ++out->ant_steps;
    }
    *length_out = length;
    return cost(length - 1, diagonals);
}

static int path_valid(const Grid *g, int start, int goal, int length, double expected) {
    if (length < 1 || g->best[0] != start || g->best[length - 1] != goal) return 0;
    int diagonal = 0;
    for (int i = 1; i < length; ++i) {
        int u = g->best[i - 1], v = g->best[i];
        int x = v % g->width - u % g->width, y = v / g->width - u / g->width;
        if ((!x && !y) || abs(x) > 1 || abs(y) > 1 || !g->open[v]) return 0;
        if (x && y) {
            if (!g->open[u + x] || !g->open[u + y * g->width]) return 0;
            ++diagonal;
        }
    }
    return cost(length - 1, diagonal) == expected;
}

static double wall_now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

int solve(Grid *g, int sx, int sy, int gx, int gy, int ants, int rounds, uint64_t seed, int mode,
          Result *out, double *history, double *times, double *phases) {
    double begin = times ? wall_now() : 0.0;
    *out = Result{};
    out->initial = out->best = INFINITY;
    out->improved_at = -1;
    out->generated = 1;
    if (sx < 0 || sx >= g->width - 2 || sy < 0 || sy >= g->height - 2 ||
        gx < 0 || gx >= g->width - 2 || gy < 0 || gy >= g->height - 2 ||
        mode < 0 || mode > 2 || ants < 1 || rounds < 1 || rounds > MAX_ROUNDS) return -1;
    int start = (sy + 1) * g->width + sx + 1;
    int goal = (gy + 1) * g->width + gx + 1;
    if (!g->open[start] || !g->open[goal]) return -1;
    if (start == goal) {
        g->best[0] = start;
        out->status = 2;
        out->length = 1;
        out->initial = out->best = 0.0;
        if (history) history[0] = 0.0;
        if (times) times[0] = wall_now()-begin;
        return out->status;
    }
    int best_length = initial_path(g, start, goal, out);
    if (times) times[0] = wall_now()-begin;
    if (best_length <= 0) return best_length;
    if (++g->run == 0) {
        memset(g->deposit_run, 0, (size_t)g->size * DIRECTIONS * sizeof(*g->deposit_run));
        ++g->run;
    }
    const double retention = 0.8;
    double tau0 = 0.5 / out->initial, floor_value = 0.1 * tau0;
    double tau_max = 5.0 / out->initial;
    if (mode != 0) tau0 = tau_max;
    double decay[MAX_ROUNDS + 1];
    decay[0] = 1.0;
    for (int i = 1; i <= rounds; ++i) decay[i] = retention * decay[i - 1];
    if (history) history[0] = out->initial;

    for (int epoch = 0; epoch < rounds; ++epoch) {
        /* All walkers read the same trails. Taking the minimum online is equivalent
           to comparing the iteration best once construction is finished. */
        double ant_begin = times ? wall_now() : 0.0;
        for (int ant = 0; ant < ants; ++ant) {
            if (wall_now() >= g->deadline) return -3;
            int length = 0;
            double value = walk(g, start, goal, epoch, &seed, tau0, floor_value, decay, mode, out, &length);
            ++out->evaluations;
            if (out->status == -3) return -3;
            if (!length) continue;
            ++out->completed;
            if (value < out->best) {
                out->best = value;
                best_length = length;
                memcpy(g->best, g->path, (size_t)length * sizeof(*g->best));
                if (out->improved_at < 0) out->improved_at = epoch + 1;
            }
        }
        double ant_end = times ? wall_now() : 0.0;
        const double deposit = 1.0 / out->best;
        for (int i = 1; i < best_length; ++i) {
            if ((i & 255) == 0 && wall_now() >= g->deadline) return -3;
            int u = g->best[i - 1], v = g->best[i], d = 0;
            while (g->offset[d] != v - u) ++d;
            int edge = DIRECTIONS * u + d;
            /* The floor belongs AFTER evaporation plus deposit. */
            double value = retention * trail(g, edge, epoch, tau0, floor_value, decay) + deposit;
            if (mode != 0 && value > tau_max) value = tau_max;
            g->deposit_value[edge] = value < floor_value ? floor_value : value;
            g->deposit_round[edge] = (uint16_t)(epoch + 1);
            g->deposit_run[edge] = g->run;
        }
        if (times) {
            double end = wall_now();
            times[epoch + 1] = end - begin;
            phases[0] += ant_end - ant_begin;
            phases[1] += end - ant_end;
        }
        if (history) history[epoch + 1] = out->best;
    }
    out->length = best_length;
    out->status = path_valid(g, start, goal, best_length, out->best) ? 1 : -2;
    return out->status;
}

void copy_path(const Grid *g, int *xy, int length) {
    for (int i = 0; i < length; ++i) {
        xy[2 * i] = g->best[i] % g->width - 1;
        xy[2 * i + 1] = g->best[i] / g->width - 1;
    }
}

} // extern "C"
