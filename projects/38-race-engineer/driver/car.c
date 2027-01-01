// Many Formula 1 cars on one Interlagos. Each has a front and a rear axle, wheels that can lock or spin, tyres that can slide, and a white line on either side.
// The grip, downforce, drag and power are those of the lap model on the page. What that model doesn't need is marked "assumed" or has its source.
#include <math.h>
#include <string.h>
#define G 9.81
#define N 862      // places along the track
#define LOOK 14    // places ahead that the driver sees
#define SEEN (13 + 3 * LOOK)

typedef struct { double x, y, yaw, u, v, r, steer, pedal, s, d, h, ax, dist, wf, wr; int seg, age, slow; } Car;  // u and v: speed along and across the car. r: how fast it turns. wf and wr: how fast the tread of the front and rear wheels goes round

static double P[N][2], L[N][2], low[N], high[N], slope[N], cum[N + 1], bend[N], step_m[N];
static int flap[N];
static double MU, NOSE, TAIL, DRAG, OPEN, POWER, TRACTION, BRAKING, AIR, STOP;
static const double MASS = 808, WHEELBASE = 3.6, FRONT = 0.4525, HEIGHT = 0.3, BRAKES = 0.56;  // as on the page, with 10 kg of fuel
static const double TURNING = 620;  // kg m2. Limebeer, Perantoni and Rao (2014) give 450 for a 660 kg car 3.4 m long; this is the same car made heavier and longer
static const double PEAK = 0.148, LONG = 0.105, SHAPE = 1.9;  // the slip at which a tyre grips best, sideways (8.5 degrees) and along (10.5%), and the shape of its curve, from the same paper
static const double SLIDING = 0.88;  // a tyre that only slides keeps this share of its best grip: 0.75 against 0.85 for a road tyre on dry tarmac (Wong, Theory of Ground Vehicles, table 1.2)
static const double WHEELS = 17, DRIVEN = 40;  // kg at the tread for two wheels. 1.1 and 1.3 kg m2 a wheel are a GT car's (University of Southampton), on a 0.36 m wheel. That the engine and gears double it at the back is assumed
static const double LOCK = 0.35, STEERING = 0.9, FIRST = 14000;  // assumed: most steering (rad), how fast it moves (rad/s) and the most push in the low gears (N)
static const double ahead[LOOK] = {5, 10, 18, 28, 40, 55, 72, 92, 115, 140, 170, 205, 245, 290};  // metres

static inline int w(int i) { return ((i % N) + N) % N; }

void setup(const double *middle, const double *lo, const double *hi, const double *hill, const int *open, const double *c) {
  memcpy(P, middle, sizeof P); memcpy(low, lo, sizeof low); memcpy(high, hi, sizeof high); memcpy(slope, hill, sizeof slope); memcpy(flap, open, sizeof flap);
  MU = c[0]; NOSE = c[1]; TAIL = c[2]; DRAG = c[3]; OPEN = c[4]; POWER = c[5]; TRACTION = c[6]; BRAKING = c[7]; AIR = c[8];
  STOP = 1.05 * BRAKING * MU * (MASS * G + AIR / 2 * 92 * 92 * (NOSE + TAIL));  // assumed: a full press can just lock the wheels at 330 km/h, so slower than that the driver has to ease off as the car loses downforce
  cum[0] = 0;
  for (int i = 0; i < N; i++) {
    int a = w(i - 1), b = w(i + 1);
    double dx = P[b][0] - P[a][0], dy = P[b][1] - P[a][1], l = hypot(dx, dy);
    L[i][0] = -dy / l; L[i][1] = dx / l;
    step_m[i] = hypot(P[b][0] - P[i][0], P[b][1] - P[i][1]); cum[i + 1] = cum[i] + step_m[i];
  }
  double raw[N];
  for (int i = 0; i < N; i++) {
    int a = w(i - 1), b = w(i + 1);
    double h = atan2(P[b][1] - P[i][1], P[b][0] - P[i][0]) - atan2(P[i][1] - P[a][1], P[i][0] - P[a][0]);
    raw[i] = 2 * atan2(sin(h), cos(h)) / (step_m[a] + step_m[i]);
  }
  for (int i = 0; i < N; i++) bend[i] = (raw[w(i - 2)] + 2 * raw[w(i - 1)] + 3 * raw[i] + 2 * raw[w(i + 1)] + raw[w(i + 2)]) / 9;
}
double length(void) { return cum[N]; }

static double along(const Car *c, int i) {
  int j = w(i + 1);
  return ((c->x - P[i][0]) * (P[j][0] - P[i][0]) + (c->y - P[i][1]) * (P[j][1] - P[i][1])) / (step_m[i] * step_m[i]);
}
// Where the car is on the track, searched for from where it last was: s metres along, d metres left of the middle and h radians turned from the road.
static void locate(Car *c) {
  double t = along(c, c->seg);
  for (int k = 0; k < 8 && (t < 0 || t > 1); k++) {
    int way = t < 0 ? -1 : 1, next = w(c->seg + way);
    double other = along(c, next);
    if (way < 0 ? other > 1 : other < 0) { if (way < 0) t = 0; else t = 1; break; }  // outside a kink, between two pieces
    c->seg = next; t = other;
  }
  t = t < 0 ? 0 : t > 1 ? 1 : t;
  int i = c->seg, j = w(i + 1);
  double lx = L[i][0] * (1 - t) + L[j][0] * t, ly = L[i][1] * (1 - t) + L[j][1] * t, n = hypot(lx, ly);
  lx /= n; ly /= n;
  c->s = cum[i] + t * step_m[i];
  c->d = (c->x - P[i][0] - t * (P[j][0] - P[i][0])) * lx + (c->y - P[i][1] - t * (P[j][1] - P[i][1])) * ly;
  double e = c->yaw - atan2(-lx, ly);
  c->h = atan2(sin(e), cos(e));
}
static double edge(const double *e, const Car *c) { double t = (c->s - cum[c->seg]) / step_m[c->seg]; return e[c->seg] * (1 - t) + e[w(c->seg + 1)] * t; }

// One axle over a short time: what its wheels do and the force on the road. `turn` is the push of the engine, `stop` the most the brakes can hold back,
// `best` the share of the grip that the lap model can use along the car. A tyre has one grip to share, so a locked or spinning wheel can hardly steer.
static void axle(double *wheel, double turn, double stop, double heavy, double slip, double load, double u, double best, double grip, double t, double *fx, double *fy) {
  double cap = grip * MU * load, uu = fmax(fabs(u), 3), side = slip / PEAK;
  *fx = *fy = 0;
  for (int k = 0; k < 2; k++) {
    double along = (*wheel - u) / uu / LONG, all = fmax(hypot(along, side), 1e-6), hold = sin(SHAPE * atan(M_PI / (2 * atan(SHAPE)) * all));
    if (all > 1 && hold < SLIDING) hold = SLIDING;
    double stiff = best * cap * hold / all / LONG / uu;  // newtons for each metre a second between the tread and the road
    double next = (*wheel + t / 2 / heavy * (stiff * u + turn)) / (1 + t / 2 / heavy * stiff), held = t / 2 / heavy * stop / (1 + t / 2 / heavy * stiff);
    *wheel = next > held ? next - held : next < -held ? next + held : 0;  // brakes can stop a wheel, whichever way it goes round, but not turn it
    *fx += stiff * (*wheel - u) / 2; *fy -= cap * hold * side / all / 2;
  }
}

static double toward(double now, double goal, double most) { double gap = goal - now; return now + (gap > most ? most : gap < -most ? -most : gap); }

static void step(Car *c, double steering, double pedal, double grip, double t) {
  c->steer = toward(c->steer, steering * LOCK, STEERING * t); c->pedal = toward(c->pedal, pedal, 10 * t);
  double u = c->u, v = c->v, r = c->r, a = (1 - FRONT) * WHEELBASE, b = FRONT * WHEELBASE, q = AIR / 2 * u * u, uu = fmax(fabs(u), 3), whole = hypot(u, v);
  double front = fmax(FRONT * MASS * G + q * NOSE - MASS * c->ax * HEIGHT / WHEELBASE, 0), rear = fmax((1 - FRONT) * MASS * G + q * TAIL + MASS * c->ax * HEIGHT / WHEELBASE, 0);
  double push = c->pedal > 0 ? c->pedal * fmin(POWER / fmax(c->wr, 3), FIRST) : 0, stop = c->pedal < 0 ? -c->pedal * STOP : 0;
  double xf, yf, xr, yr;
  axle(&c->wf, 0, stop * BRAKES, WHEELS, atan2(v + a * r, uu) - c->steer, front, u, BRAKING, grip, t, &xf, &yf);
  axle(&c->wr, push, stop * (1 - BRAKES), DRIVEN, atan2(v - b * r, uu), rear, u, stop > 0 ? BRAKING : TRACTION, grip, t, &xr, &yr);
  double cs = cos(c->steer), sn = sin(c->steer), X = xf * cs - yf * sn + xr, side = xf * sn + yf * cs;
  double drag = AIR / 2 * (flap[c->seg] && c->pedal >= 0 ? OPEN : DRAG) * u * fabs(u);
  c->ax += (X / MASS - c->ax) * fmin(1, t / 0.03);
  c->u += t * ((X - drag - MASS * G * slope[c->seg]) / MASS + v * r);
  c->v += t * ((side + yr) / MASS - u * r);
  c->r += t * (a * side - b * yr) / TURNING;
  if (whole < 3) { c->v *= exp(-t * 8 * (3 - whole) / 3); if (whole < 0.5) c->r *= exp(-t * 8 * (3 - whole) / 3); }  // the sums above break down when the car barely moves
  c->yaw += t * c->r;
  c->x += t * (c->u * cos(c->yaw) - c->v * sin(c->yaw)); c->y += t * (c->u * sin(c->yaw) + c->v * cos(c->yaw));
}

int seen_size(void) { return SEEN; }
int car_size(void) { return sizeof(Car); }
// All that the driver is told: its own movement, how far each white line is, the slope, and where the road goes over the next 290 metres.
static void see(const Car *c, float *o) {
  double C = cos(c->yaw), S = sin(c->yaw);
  int k = 0;
  o[k++] = c->u / 50; o[k++] = c->v / 5; o[k++] = c->r; o[k++] = c->steer / LOCK; o[k++] = c->pedal; o[k++] = (edge(high, c) - c->d) / 8; o[k++] = (c->d - edge(low, c)) / 8;
  o[k++] = c->h * 2; o[k++] = c->ax / 30; o[k++] = slope[c->seg] * 10; o[k++] = flap[c->seg];
  double uu = fmax(c->u, 3); o[k++] = fmin((c->wf - c->u) / uu * 3, 2); o[k++] = fmin((c->wr - c->u) / uu * 3, 2);  // it can feel a wheel lock or spin
  for (int j = 0; j < LOOK; j++) {
    double s = c->s + ahead[j];
    if (s >= cum[N]) s -= cum[N];
    int g = (int)(s / cum[N] * N);
    if (g >= N) g = N - 1;
    while (cum[g] > s) g--;
    while (cum[g + 1] <= s) g++;
    double t = (s - cum[g]) / step_m[g];
    int m = w(g + 1);
    double x = P[g][0] * (1 - t) + P[m][0] * t - c->x, y = P[g][1] * (1 - t) + P[m][1] * t - c->y;
    o[k++] = (x * C + y * S) / ahead[j] - 1; o[k++] = (y * C - x * S) / ahead[j] * 3; o[k++] = (bend[g] * (1 - t) + bend[m] * t) * 40;
  }
}
void look(const Car *c, int n, float *o) { for (int i = 0; i < n; i++) see(c + i, o + i * SEEN); }

// The attempt ends when the whole car is past a white line, which is how Formula 1 counts it.
static int gone(const Car *c) { double half = fabs(cos(c->h)) + 2.8 * fabs(sin(c->h)); return c->d - half > edge(high, c) || c->d + half < edge(low, c); }
static int spun(const Car *c) { return fabs(c->h) > 2 || (c->u > 5 && fabs(c->v) > 0.27 * c->u); }  // assumed: more than 15 degrees sideways is a spin

void place(Car *c, double s, double d, double turn, double speed) {
  memset(c, 0, sizeof *c);
  while (s < 0) s += cum[N];
  while (s >= cum[N]) s -= cum[N];
  int g = 0;
  while (cum[g + 1] <= s) g++;
  double t = (s - cum[g]) / step_m[g];
  int m = w(g + 1);
  c->x = P[g][0] * (1 - t) + P[m][0] * t + d * L[g][0]; c->y = P[g][1] * (1 - t) + P[m][1] * t + d * L[g][1];
  c->yaw = atan2(-L[g][0], L[g][1]) + turn; c->u = c->wf = c->wr = speed; c->seg = g;
  locate(c);
}

// One decision, 50 ms long, for each of n cars. The reward is the distance covered along the track, and leaving it or spinning costs more the faster the car was going.
// ended: 1 off the track, 2 spun or stopped, 3 out of time. `fresh` has the place, offset, turn and speed each car starts again with.
void run(Car *cars, int n, const float *acts, float *o, float *reward, int *ended, float *last, const double *fresh, int most) {
  for (int i = 0; i < n; i++) {
    Car *c = cars + i;
    double was = c->s, steering = fmin(fmax(acts[2 * i], -1), 1), pedal = fmin(fmax(acts[2 * i + 1], -1), 1);
    int off = 0;
    for (int k = 0; k < 10 && !off; k++) { step(c, steering, pedal, 1, 0.005); locate(c); off = gone(c); }
    double went = c->s - was;
    if (went > cum[N] / 2) went -= cum[N];
    if (went < -cum[N] / 2) went += cum[N];
    c->dist += went; c->age++; c->slow = c->u < 4 ? c->slow + 1 : 0;
    ended[i] = off ? 1 : c->slow > 100 || spun(c) ? 2 : c->age >= most ? 3 : 0;
    reward[i] = (went - (ended[i] == 1 || ended[i] == 2 ? 10 + 0.008 * c->u * c->u : 0)) / 4;
    if (ended[i]) { see(c, last + i * SEEN); if (fresh) place(c, fresh[4 * i], fresh[4 * i + 1], fresh[4 * i + 2], fresh[4 * i + 3]); }
    see(c, o + i * SEEN);
  }
}
void tell(const Car *c, double *o) { o[0] = c->seg + (c->s - cum[c->seg]) / step_m[c->seg]; o[1] = c->d; o[2] = c->h; o[3] = c->u; o[4] = c->v; o[5] = c->steer; o[6] = c->pedal; o[7] = c->dist; o[8] = c->r; o[9] = c->wf; o[10] = c->wr; o[11] = c->x; o[12] = c->y; o[13] = c->yaw; }

// What is left of an attempt once the car is lost: for 50 ms it slides on ground with `grip` times the road's grip, with the pedals and steering as told.
void slide(Car *c, double steering, double pedal, double grip) { for (int k = 0; k < 10; k++) step(c, steering, pedal, grip, 0.005); }
