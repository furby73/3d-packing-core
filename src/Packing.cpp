#include "Packing.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <limits>
#include <numeric>
#include <random>
#include <stdexcept>
#include <string>
#include <tuple>

using namespace std;

namespace {

using Clock = chrono::steady_clock;

struct Pose {
    Vec3 rot;
    Mat3 r;
    AABB box; // at the origin
};

struct State {
    vector<Placement> placements;
    vector<Mat3> mats;
    vector<AABB> boxes;
};

using Overlaps = vector<pair<size_t, size_t>>;

bool fits(const AABB &box, const Vec3 &size) {
    const Vec3 e = box.max - box.min;
    return e.x <= size.x * (1 + 1e-10) && e.y <= size.y * (1 + 1e-10) && (size.z == 0 || e.z <= size.z * (1 + 1e-10));
}

Pose orient(const Mesh &mesh, const Vec3 &rot) {
    Pose p;
    p.rot = rot;
    Transform t;
    t.rot = rot;
    p.r = t.matrix();
    p.box = tight_aabb(mesh, p.r, {0, 0, 0});
    return p;
}

void place(State &s, size_t i, size_t bin, const Pose &p, const Vec3 &at) {
    s.placements[i] = {{at - p.box.min, p.rot}, bin};
    s.mats[i] = p.r;
    s.boxes[i].min = at;
    s.boxes[i].max = at + (p.box.max - p.box.min);
}

bool conflict(const vector<Mesh> &meshes, const State &s, size_t i, size_t j, double gap) {
    return s.placements[i].bin == s.placements[j].bin &&
           meshes_conflict(meshes[i], s.mats[i], s.placements[i].transform.pos, s.boxes[i], meshes[j], s.mats[j],
                           s.placements[j].transform.pos, s.boxes[j], gap);
}

double height(const AABB &box) { return box.max.z - box.min.z; }

double top(const State &s) {
    double z = 0;
    for(auto &box : s.boxes) umax(z, box.max.z);
    return z;
}

size_t normalize_bins(vector<Placement> &placements) {
    vector<size_t> ids;
    for(auto &p : placements) ids.push_back(p.bin);
    sort(ids.begin(), ids.end());
    ids.erase(unique(ids.begin(), ids.end()), ids.end());
    for(auto &p : placements) p.bin = lower_bound(ids.begin(), ids.end(), p.bin) - ids.begin();
    return ids.size();
}

// Candidate minimum corners along one axis: walls, next to each part, and level with each part.
vector<double> positions(double size, double ext, int axis, const State &s, const vector<size_t> &placed, size_t bin,
                         double gap) {
    vector<double> res = {0, max(0.0, size - ext)};
    auto get = [axis](const Vec3 &v) { return axis == 0 ? v.x : axis == 1 ? v.y : v.z; };
    for(size_t j : placed) {
        if(s.placements[j].bin != bin) continue;
        res.push_back(get(s.boxes[j].max) + gap);
        res.push_back(get(s.boxes[j].min) - ext - gap);
        res.push_back(get(s.boxes[j].min));
    }
    res.erase(remove_if(res.begin(), res.end(), [&](double v) { return v < 0 || v + ext > size + 1e-10 * size; }),
              res.end());
    sort(res.begin(), res.end());
    res.erase(unique(res.begin(), res.end()), res.end());
    return res;
}

State make_state(const vector<Mesh> &meshes, const vector<Placement> &placements) {
    State s;
    s.placements = placements;
    s.mats.resize(meshes.size());
    s.boxes.resize(meshes.size());
    for(size_t i = 0; i < meshes.size(); i++) {
        s.mats[i] = placements[i].transform.matrix();
        s.boxes[i] = tight_aabb(meshes[i], s.mats[i], placements[i].transform.pos);
    }
    return s;
}

// Randomized insertion with bounded backtracking: every prefix is feasible, a dead end
// undoes up to three insertions, then the search restarts with a new order.
bool construct_attempt(const vector<Mesh> &meshes, const PackingOptions &o, const vector<vector<Pose>> &poses, State &s,
                       size_t target, mt19937 &rng, const function<bool()> &expired, PackingResult &stats,
                       const function<void()> &report) {
    struct Candidate {
        size_t bin, rot;
        Vec3 at;
    };
    struct Frame {
        vector<Pose> rots;
        vector<Candidate> candidates;
        size_t next = 0;
    };
    const size_t n = meshes.size();
    uniform_real_distribution<double> unit(0, 1), angle(-180, 180);
    while(!expired()) {
        stats.restarts++;
        vector<size_t> order(n);
        iota(order.begin(), order.end(), 0);
        vector<double> prio(n);
        for(size_t i = 0; i < n; i++) prio[i] = poses[i][0].box.volume() * (0.5 + unit(rng));
        if(stats.restarts % 3 == 0) shuffle(order.begin(), order.end(), rng);
        else stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) { return prio[a] > prio[b]; });

        vector<size_t> placed;
        vector<Frame> frames(n);
        size_t depth = 0, furthest = 0, backtracks = 0;
        while(!expired()) {
            const size_t i = order[depth];
            auto &frame = frames[depth];
            if(frame.candidates.empty()) {
                auto &rots = frame.rots;
                rots = poses[i];
                for(int j = 0; !o.orthogonal && j < 2 && !expired(); j++) {
                    auto p = orient(meshes[i], {angle(rng), angle(rng), angle(rng)});
                    if(fits(p.box, o.size)) rots.push_back(p);
                }
                shuffle(rots.begin(), rots.end(), rng);
                size_t used = 0;
                for(size_t j : placed) umax(used, s.placements[j].bin + 1);
                // empty bins are interchangeable: try only the first one
                const size_t bins = min(target, used + 1);
                for(size_t bin = 0; bin < bins && !expired(); bin++) {
                    for(size_t k = 0; k < rots.size(); k++) {
                        const auto &p = rots[k];
                        if(expired()) break;
                        const Vec3 e = p.box.max - p.box.min;
                        auto xs = positions(o.size.x, e.x, 0, s, placed, bin, o.gap);
                        auto ys = positions(o.size.y, e.y, 1, s, placed, bin, o.gap);
                        auto zs = positions(o.size.z, e.z, 2, s, placed, bin, o.gap);
                        if(xs.empty() || ys.empty() || zs.empty()) continue;
                        vector<Vec3> points;
                        if(xs.size() * ys.size() * zs.size() <= 96) {
                            for(double z : zs)
                                for(double y : ys)
                                    for(double x : xs) points.push_back({x, y, z});
                        } else {
                            points.push_back({0, 0, 0});
                            for(int j = 0; j < 95; j++)
                                points.push_back({xs[rng() % xs.size()], ys[rng() % ys.size()], zs[rng() % zs.size()]});
                        }
                        // jittered copies let concave parts nest when their boxes overlap
                        for(int j = 0; j < 8; j++) {
                            const Vec3 q = points[rng() % points.size()];
                            points.push_back({clamp(q.x + (unit(rng) - 0.5) * e.x, 0.0, max(0.0, o.size.x - e.x)),
                                              clamp(q.y + (unit(rng) - 0.5) * e.y, 0.0, max(0.0, o.size.y - e.y)),
                                              clamp(q.z + (unit(rng) - 0.5) * e.z, 0.0, max(0.0, o.size.z - e.z))});
                        }
                        for(auto &q : points)
                            if(o.objective == Objective::bins || q.z + e.z < o.size.z)
                                frame.candidates.push_back({bin, k, q});
                    }
                }
                shuffle(frame.candidates.begin(), frame.candidates.end(), rng);
                if(o.objective == Objective::height || stats.restarts % 3 != 0) {
                    auto score = [&](const Candidate &c) {
                        if(o.objective == Objective::height) return c.at.z + height(rots[c.rot].box);
                        return c.bin * 3.0 + c.at.x / o.size.x + c.at.y / o.size.y + c.at.z / o.size.z;
                    };
                    stable_sort(frame.candidates.begin(), frame.candidates.end(),
                                [&](const Candidate &a, const Candidate &b) { return score(a) < score(b); });
                }
            }
            bool found = 0;
            while(frame.next < frame.candidates.size() && !expired()) {
                const auto &c = frame.candidates[frame.next++];
                place(s, i, c.bin, frame.rots[c.rot], c.at);
                stats.iterations++;
                found = 1;
                for(size_t j : placed)
                    if(conflict(meshes, s, i, j, o.gap)) {
                        found = 0;
                        break;
                    }
                if(found) break;
            }
            if(found) {
                placed.push_back(i);
                if(++depth == n) return true;
                umax(furthest, depth);
                if(depth < n) frames[depth] = {};
            } else {
                frames[depth] = {};
                if(depth == 0 || furthest - depth >= 3 || ++backtracks > 32) break;
                depth--;
                placed.pop_back();
            }
            report();
        }
    }
    return false;
}

// Rows, then layers, then bins in input order. Always complete, even when time runs out.
size_t shelf_seed(State &s, const PackingOptions &o, const vector<vector<Pose>> &poses) {
    Vec3 at{};
    double row_end = 0, layer_top = 0;
    size_t bin = 0;
    double gap = o.gap;
    if(gap == 0)
        for(auto &part : poses)
            if(part.front().box.volume() == 0) {
                gap = 1e-12 * max(o.size.x, o.size.y);
                break;
            }
    for(size_t i = 0; i < poses.size(); i++) {
        const auto &p = poses[i].front();
        const Vec3 e = p.box.max - p.box.min;
        if(at.x > 0 && at.x + e.x > o.size.x * (1 + 1e-10)) {
            at.x = 0;
            at.y = row_end + gap;
        }
        if(at.y > 0 && at.y + e.y > o.size.y * (1 + 1e-10)) {
            at = {0, 0, layer_top + gap};
            row_end = 0;
        }
        if(o.size.z > 0 && at.z + e.z > o.size.z * (1 + 1e-10)) {
            bin++;
            at = {};
            row_end = layer_top = 0;
        }
        place(s, i, bin, p, at);
        umax(row_end, s.boxes[i].max.y);
        umax(layer_top, s.boxes[i].max.z);
        at.x += e.x + gap;
    }
    return bin + 1;
}

// Remove `used` from the maximal empty boxes. The six residuals of a cut box overlap,
// which keeps holes that span earlier cuts; only maximal boxes are kept.
void occupy(vector<AABB> &spaces, const AABB &used) {
    vector<AABB> rest, cut;
    for(auto &s : spaces) {
        if(s.max.x <= used.min.x || used.max.x <= s.min.x || s.max.y <= used.min.y || used.max.y <= s.min.y ||
           s.max.z <= used.min.z || used.max.z <= s.min.z) {
            rest.push_back(s);
            continue;
        }
        for(double Vec3::*axis : {&Vec3::x, &Vec3::y, &Vec3::z}) {
            if(used.min.*axis > s.min.*axis) {
                AABB part = s;
                part.max.*axis = used.min.*axis;
                cut.push_back(part);
            }
            if(used.max.*axis < s.max.*axis) {
                AABB part = s;
                part.min.*axis = used.max.*axis;
                cut.push_back(part);
            }
        }
    }
    // an old untouched maximal box cannot be inside a newly cut one
    sort(cut.begin(), cut.end(), [](const AABB &a, const AABB &b) { return a.volume() > b.volume(); });
    for(auto &s : cut)
        if(none_of(rest.begin(), rest.end(), [&](const AABB &r) { return r.contains(s.min) && r.contains(s.max); }))
            rest.push_back(s);
    spaces = move(rest);
}

// The pose and empty box corner where the part's top is lowest.
const Pose *lowest_space(const vector<AABB> &spaces, const vector<Pose> &poses, double gap, Vec3 &at) {
    const Vec3 pad{gap, gap, gap};
    const Pose *res = nullptr;
    tuple<double, double, double, double> best;
    for(auto &space : spaces) {
        const Vec3 room = space.max - space.min;
        for(auto &p : poses) {
            const Vec3 e = p.box.max - p.box.min + pad;
            if(e.x > room.x || e.y > room.y || e.z > room.z) continue;
            auto score = make_tuple(space.min.z + e.z, space.min.y, space.min.x, room.x - e.x);
            if(!res || score < best) {
                res = &p;
                best = score;
                at = space.min;
            }
        }
    }
    return res;
}

// Largest parts first, each into the lowest empty box. Boxes are padded on their positive
// sides by the gap, so parts keep apart but may still touch the walls.
void pack_empty_spaces(const PackingOptions &o, const vector<vector<Pose>> &poses, const vector<size_t> &order,
                       State &s, PackingResult &best, const function<bool()> &expired) {
    const Vec3 pad{o.gap, o.gap, o.gap};
    const AABB empty{{0, 0, 0}, Vec3{o.size.x, o.size.y, o.size.z == 0 ? best.height : o.size.z} + pad};
    vector<vector<AABB>> bins;
    State trial = s;
    for(size_t i : order) {
        Vec3 at{};
        size_t bin = 0;
        const Pose *p = nullptr;
        for(; bin < best.bin_count; bin++) {
            if(expired()) {
                best.baseline_timed_out = true;
                return;
            }
            const bool fresh = bin == bins.size();
            if(fresh) bins.push_back({empty});
            p = lowest_space(bins[bin], poses[i], o.gap, at);
            if(p) break;
            if(fresh) return;
        }
        if(!p) return;
        place(trial, i, bin, *p, at);
        occupy(bins[bin], {trial.boxes[i].min, trial.boxes[i].max + pad});
    }
    const double z = top(trial);
    if(bins.size() < best.bin_count || (bins.size() == best.bin_count && z < best.height)) {
        best.bin_count = bins.size();
        best.height = z;
        s = move(trial);
    }
}

// Lowers parts even when another part pins the top: each high part is removed and
// put into the lowest empty box left by the others, then every part drops as far as it can.
void compact_height(const vector<Mesh> &meshes, const PackingOptions &o, const vector<vector<Pose>> &poses,
                    PackingResult &best, const function<double()> &elapsed) {
    const double gap = o.gap;
    auto expired = [&] { return elapsed() >= o.seconds; };
    State s = make_state(meshes, best.placements);
    vector<size_t> order(meshes.size());
    iota(order.begin(), order.end(), 0);
    stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) { return s.boxes[a].max.z > s.boxes[b].max.z; });
    const Vec3 pad{gap, gap, gap};
    for(size_t i : order) {
        if(elapsed() >= 0.98 * o.seconds) break;
        const AABB prev = s.boxes[i];
        if(prev.max.z <= height(poses[i].front().box) || prev.volume() == 0) continue;
        vector<AABB> spaces{{{0, 0, 0}, Vec3{o.size.x, o.size.y, prev.max.z} + pad}};
        for(size_t j = 0; j < meshes.size(); j++) {
            if(j != i) occupy(spaces, {s.boxes[j].min, s.boxes[j].max + pad});
            if(elapsed() >= 0.98 * o.seconds) break;
        }
        if(elapsed() >= 0.98 * o.seconds) break;
        Vec3 at;
        const Pose *p = lowest_space(spaces, poses[i], gap, at);
        if(p && at.z + height(p->box) < prev.max.z - 1e-10 * prev.max.z) {
            const Placement saved = s.placements[i];
            const Mat3 r = s.mats[i];
            place(s, i, 0, *p, at);
            if(any_of(order.begin(), order.end(), [&](size_t j) { return i != j && conflict(meshes, s, i, j, gap); })) {
                s.boxes[i] = prev;
                s.placements[i] = saved;
                s.mats[i] = r;
            }
        }
    }
    stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) { return s.boxes[a].min.z < s.boxes[b].min.z; });
    for(size_t i : order) {
        if(expired()) break;
        const AABB old = s.boxes[i];
        if(old.min.z <= 0) continue;
        const double z0 = s.placements[i].transform.pos.z;
        vector<size_t> near;
        vector<double> levels{0};
        for(size_t j = 0; j < meshes.size(); j++) {
            const AABB &b = s.boxes[j];
            if(i == j || b.min.x > old.max.x + gap || old.min.x > b.max.x + gap || b.min.y > old.max.y + gap ||
               old.min.y > b.max.y + gap || b.min.z > old.max.z + gap)
                continue;
            near.push_back(j);
            if(b.max.z + gap < old.min.z) levels.push_back(b.max.z + gap);
        }
        sort(levels.begin(), levels.end());
        levels.erase(unique(levels.begin(), levels.end()), levels.end());
        for(double z : levels) {
            if(expired()) break;
            const double drop = old.min.z - z;
            s.boxes[i].min.z = z;
            s.boxes[i].max.z = old.max.z - drop;
            s.placements[i].transform.pos.z = z0 - drop;
            if(none_of(near.begin(), near.end(), [&](size_t j) { return conflict(meshes, s, i, j, gap); })) break;
            s.boxes[i] = old;
            s.placements[i].transform.pos.z = z0;
        }
    }
    best.height = top(s);
    best.placements = move(s.placements);
}

// objective ranks legal layouts, energy is the geometric part of the Metropolis energy
struct Cost {
    double objective;
    double energy;
    size_t focus;
};

Cost packing_cost(const PackingOptions &o, const State &s, double scale, vector<size_t> &loads) {
    const size_t n = s.boxes.size();
    size_t focus = 0;
    if(o.objective == Objective::height) {
        double sum = 0;
        for(size_t i = 0; i < n; i++) {
            sum += s.boxes[i].max.z;
            if(s.boxes[i].max.z > s.boxes[focus].max.z) focus = i;
        }
        const double mx = s.boxes[focus].max.z;
        return {mx, mx + sum / n, focus};
    }
    fill(loads.begin(), loads.end(), 0);
    for(auto &p : s.placements) loads[p.bin]++;
    auto load = [&](size_t i) { return loads[s.placements[i].bin]; };
    for(size_t i = 1; i < n; i++)
        if(load(i) < load(focus) || (load(i) == load(focus) && s.boxes[i].max.z > s.boxes[focus].max.z)) focus = i;
    const double bins = count_if(loads.begin(), loads.end(), [](size_t c) { return c > 0; });
    const double frac = bins > 1 ? double(load(focus)) / n : 0;
    return {bins, scale * (bins + frac), focus};
}

// Weight of the overlap penalty over the run: near zero early, steep in the middle.
double santa_curve(double t) {
    const double tail = pow(1.0 - abs(t - 0.5), 16);
    const double right = 1.0 / (1.0 + tail);
    return t < 0.5 ? 1.0 - right : right;
}

// Starts feasible and keeps the best feasible layout seen; overlaps are allowed during the walk.
void anneal(const vector<Mesh> &meshes, const PackingOptions &o, const vector<vector<Pose>> &poses, State &s,
            size_t slots, double goal, double scale, mt19937 &rng, const function<double()> &elapsed,
            const function<void()> &report, PackingResult &stats) {
    const size_t n = meshes.size();
    uniform_real_distribution<double> unit(0, 1), angle(-180, 180);
    vector<size_t> loads(slots);
    Cost cur = packing_cost(o, s, scale, loads);
    State best = s;
    Overlaps overlaps, next_overlaps;
    Cost best_cost = cur;
    const double start = elapsed();
    double box_volume = 0.0;
    for(auto &box : s.boxes) box_volume += box.volume();
    const double typical = box_volume > 0 ? cbrt(box_volume / n) : scale;
    const double low = santa_curve(0.0), high = santa_curve(1.0);
    const double ref = 0.025 * scale;
    const double t0 = o.start_temperature.value_or(ref);
    // one part's share of the mean height is ~1/n: finish cold relative to that, even after a hot start
    const double t1 = o.end_temperature.value_or(min(t0, ref / (20.0 * n)));
    const double log_hot = log(t0), log_cold = log(t1);
    size_t idle = 0;
    while(best_cost.objective > goal && elapsed() < o.seconds) {
        stats.iterations++;
        report();
        if(++idle > 12 * n) {
            s = best;
            overlaps.clear();
            cur = best_cost;
            idle = 0;
            stats.restarts++;
        }
        size_t i = unit(rng) < 0.4 ? cur.focus : rng() % n;
        if(!overlaps.empty() && unit(rng) < 0.8) {
            const auto &pr = overlaps[rng() % overlaps.size()];
            i = rng() % 2 ? pr.first : pr.second;
        }
        const Placement old = s.placements[i];
        const AABB old_box = s.boxes[i];
        const Mat3 old_r = s.mats[i];
        Pose pose{old.transform.rot, old_r, {old_box.min - old.transform.pos, old_box.max - old.transform.pos}};
        size_t bin = old.bin;
        Vec3 pos = old_box.min;
        if(unit(rng) < 0.5) {
            // slide along one axis by up to the part's own size
            double Vec3::*axes[] = {&Vec3::x, &Vec3::y, &Vec3::z};
            const auto axis = axes[rng() % 3];
            const double step = (old_box.max - old_box.min).*axis;
            pos.*axis += step * (unit(rng) - unit(rng));
        } else {
            // drop into the lowest empty space: of a strip of this bin, or anywhere in another bin
            bin = slots == 1 ? 0 : rng() % slots;
            const Vec3 pad{o.gap, o.gap, o.gap};
            const double ceil = o.size.z > 0 ? o.size.z : old_box.max.z;
            if(rng() % 2) {
                pose = o.orthogonal || rng() % 2 ? poses[i][rng() % poses[i].size()]
                                                 : orient(meshes[i], {angle(rng), angle(rng), angle(rng)});
                if(!fits(pose.box, o.size)) continue;
            }
            const Vec3 size = pose.box.max - pose.box.min;
            const auto fixed = rng() % 2 ? &Vec3::x : &Vec3::y;
            const double room = max(0.0, o.size.*fixed - size.*fixed);
            const double strip_start = clamp(old_box.min.*fixed, 0.0, room);
            const double strip_width = size.*fixed + o.gap;
            const bool same_bin = bin == old.bin;
            AABB region{{0, 0, 0}, Vec3{o.size.x, o.size.y, ceil} + pad};
            if(same_bin) region.max.*fixed = strip_width;
            vector<AABB> spaces{region};
            for(size_t j = 0; j < n; j++) {
                if(j == i || s.placements[j].bin != bin) continue;
                AABB obstacle{s.boxes[j].min, s.boxes[j].max + pad};
                if(same_bin) {
                    if(obstacle.min.*fixed >= strip_start + strip_width || obstacle.max.*fixed <= strip_start ||
                       obstacle.min.z >= ceil)
                        continue;
                    obstacle.min.*fixed = 0;
                    obstacle.max.*fixed = strip_width;
                }
                occupy(spaces, obstacle);
            }
            const Pose *fit = same_bin ? nullptr : lowest_space(spaces, poses[i], o.gap, pos);
            if(fit) pose = *fit;
            else if(!lowest_space(spaces, {pose}, o.gap, pos)) continue;
            if(same_bin) pos.*fixed = strip_start;
        }
        const Vec3 e = pose.box.max - pose.box.min;
        pos.x = clamp(pos.x, 0.0, max(0.0, o.size.x - e.x));
        pos.y = clamp(pos.y, 0.0, max(0.0, o.size.y - e.y));
        pos.z = max(0.0, pos.z);
        if(o.size.z > 0) pos.z = min(pos.z, max(0.0, o.size.z - e.z));
        place(s, i, bin, pose, pos);
        const Cost nxt = packing_cost(o, s, scale, loads);
        const double progress = clamp((elapsed() - start) / (o.seconds - start), 0.0, 1.0);
        const double temp = exp((1 - progress) * log_hot + progress * log_cold);
        const double pair_penalty = typical * ((santa_curve(progress) - low) / (high - low));
        const double limit = -temp * log1p(-unit(rng));
        next_overlaps.clear();
        for(auto &pr : overlaps)
            if(pr.first != i && pr.second != i) next_overlaps.push_back(pr);
        const double geometry_change = nxt.energy - cur.energy;
        auto energy_change = [&]() {
            const double delta_pairs = double(next_overlaps.size()) - double(overlaps.size());
            return geometry_change + pair_penalty * delta_pairs;
        };
        const bool improves = tie(nxt.objective, nxt.energy) < tie(best_cost.objective, best_cost.energy);
        double change = energy_change();
        for(size_t j = 0; j < n; j++) {
            // further contacts can only make it worse
            if(change > limit && (!next_overlaps.empty() || !improves)) break;
            if(j != i && conflict(meshes, s, i, j, o.gap)) {
                next_overlaps.emplace_back(i, j);
                change = energy_change();
            }
        }
        if(next_overlaps.empty() && improves) {
            best = s;
            best_cost = nxt;
            if(o.objective == Objective::bins) stats.bin_count = size_t(nxt.objective);
            idle = 0;
        }
        if(change <= limit) {
            overlaps.swap(next_overlaps);
            cur = nxt;
        } else {
            s.placements[i] = old;
            s.boxes[i] = old_box;
            s.mats[i] = old_r;
        }
    }
    s = move(best);
}

} // namespace

PackingResult pack_meshes(const vector<Mesh> &meshes, const PackingOptions &o, const Progress &progress) {
    if(meshes.empty()) throw invalid_argument("At least one mesh is required");
    if(o.start_temperature && (!isfinite(*o.start_temperature) || *o.start_temperature <= 0))
        throw invalid_argument("Starting temperature must be positive and finite");
    if(o.end_temperature && (!isfinite(*o.end_temperature) || *o.end_temperature <= 0))
        throw invalid_argument("Ending temperature must be positive and finite");
    const bool height_mode = o.objective == Objective::height;
    if(!isfinite(o.size.x) || !isfinite(o.size.y) || !isfinite(o.size.z) || o.size.x <= 0 || o.size.y <= 0 ||
       (height_mode ? o.size.z != 0 : o.size.z <= 0) || !isfinite(o.gap) || o.gap < 0 || !isfinite(o.seconds) ||
       o.seconds <= 0)
        throw invalid_argument("Invalid container dimensions, gap or time limit");
    const auto prep_start = Clock::now();
    const size_t n = meshes.size();
    mt19937 rng(o.seed);
    uniform_real_distribution<double> angle(-180, 180);

    // Fitting poses: the 24 right-angle rotations, else one random free rotation. Lowest first.
    vector<vector<Pose>> poses(n);
    State base;
    base.placements.resize(n);
    base.mats.resize(n);
    base.boxes.resize(n);
    for(size_t i = 0; i < n; i++) {
        for(int x = 0; x < 4; x++)
            for(int y = 0; y < 4; y++)
                for(int z = 0; z < 4; z++) {
                    Pose p = orient(meshes[i], {90.0 * x, 90.0 * y, 90.0 * z});
                    if(!fits(p.box, o.size)) continue;
                    bool dup = 0;
                    for(auto &q : poses[i]) {
                        double delta = 0;
                        for(int r = 0; r < 3; r++)
                            for(int c = 0; c < 3; c++) delta += abs(q.r.m[r][c] - p.r.m[r][c]);
                        if(delta < 1e-9) {
                            dup = 1;
                            break;
                        }
                    }
                    if(!dup) poses[i].push_back(p);
                }
        if(poses[i].empty() && !o.orthogonal) {
            for(int attempt = 0; attempt < 1024; attempt++) {
                auto p = orient(meshes[i], {angle(rng), angle(rng), angle(rng)});
                if(fits(p.box, o.size)) {
                    poses[i].push_back(p);
                    break;
                }
            }
        }
        if(poses[i].empty())
            throw runtime_error("No fitting orientation found for input " + to_string(i + 1) +
                                "; increase the container dimensions or pre-orient the model");
        auto &ps = poses[i];
        auto lowest = min_element(ps.begin(), ps.end(),
                                  [](const Pose &a, const Pose &b) { return height(a.box) < height(b.box); });
        iter_swap(ps.begin(), lowest);
    }

    const auto start = Clock::now();
    auto elapsed = [&]() { return chrono::duration<double>(Clock::now() - start).count(); };
    PackingResult best;
    best.preparation_seconds = chrono::duration<double>(start - prep_start).count();
    best.bin_count = shelf_seed(base, o, poses);
    best.height = best.baseline_height = top(base);
    double lowest_axis = 0;
    for(auto &part : poses) umax(lowest_axis, height(part.front().box));
    // the shortest right-angle pose is a lower bound only when rotations are restricted
    const double height_bound = o.orthogonal ? lowest_axis : 0;
    double scale = max({lowest_axis, o.gap, best.baseline_height / n});
    if(scale == 0) scale = min(o.size.x, o.size.y);
    if(o.end_temperature && *o.end_temperature > o.start_temperature.value_or(0.025 * scale))
        throw invalid_argument("Ending temperature must not exceed the starting temperature");

    int last_percent = -1;
    size_t last_target = 0;
    auto report = [&](size_t target, bool done = false) {
        const int percent = done ? 100 : int(min(99.0, 100 * elapsed() / o.seconds));
        if(progress && (percent != last_percent || target != last_target)) {
            last_percent = percent;
            last_target = target;
            progress(percent, best.bin_count, target);
        }
    };
    report(0);

    const bool solid =
        none_of(poses.begin(), poses.end(), [](const auto &part) { return part.front().box.volume() == 0; });
    if(solid && (height_mode ? best.height > height_bound : best.bin_count > 1)) {
        vector<size_t> order(n);
        iota(order.begin(), order.end(), 0);
        stable_sort(order.begin(), order.end(),
                    [&](size_t a, size_t b) { return poses[a].front().box.volume() > poses[b].front().box.volume(); });
        pack_empty_spaces(o, poses, order, base, best, [&]() { return elapsed() >= o.seconds; });
        report(0);
    }
    best.baseline_seconds = elapsed();
    best.baseline_bin_count = best.bin_count;
    best.placements = base.placements;
    const size_t slots = best.bin_count;

    if(o.algorithm == Algorithm::anneal) {
        const double goal = height_mode ? height_bound : 1;
        if(height_mode || slots == 1 || elapsed() < o.seconds) {
            best.attempted_bin_counts.push_back(slots);
            report(slots);
            anneal(meshes, o, poses, base, slots, goal, scale, rng, elapsed, [&]() { report(slots); }, best);
            best.placements = move(base.placements);
            best.bin_count = normalize_bins(best.placements);
            best.height = top(base);
        } else {
            best.used_fallback = true;
        }
    } else if(height_mode) {
        best.attempted_bin_counts.push_back(1);
        auto tick = [&]() { report(1); };
        tick();
        // keep lowering the ceiling to the best height found
        auto search_until = [&](double until) {
            auto expired = [&]() { return elapsed() >= until; };
            while(best.height > height_bound && !expired()) {
                PackingOptions search = o;
                search.size.z = best.height;
                if(!construct_attempt(meshes, search, poses, base, 1, rng, expired, best, tick)) break;
                best.height = top(base);
                best.placements = base.placements;
            }
        };
        search_until(0.90 * o.seconds);
        if(elapsed() < o.seconds) {
            compact_height(meshes, o, poses, best, elapsed);
            search_until(o.seconds);
        }
    } else {
        // try 1, 2, ... bins, splitting the remaining time between the counts below the greedy one
        for(size_t target = 1; target <= slots; target++) {
            best.attempted_bin_counts.push_back(target);
            auto tick = [&]() { report(target); };
            tick();
            if(target == slots) break;
            const double now = elapsed();
            const double deadline = now + max(0.0, o.seconds - now) / (slots - target);
            if(construct_attempt(
                   meshes, o, poses, base, target, rng, [&]() { return elapsed() >= deadline; }, best, tick)) {
                best.placements = base.placements;
                best.bin_count = normalize_bins(best.placements);
                break;
            }
            if(elapsed() >= o.seconds && target + 1 < slots) {
                best.used_fallback = true;
                break;
            }
        }
    }
    if(height_mode) best.used_fallback = best.height == best.baseline_height && best.height > height_bound;
    best.search_seconds = elapsed();
    validate_packing(meshes, o, best);
    report(last_target, true);
    return best;
}

void validate_packing(const vector<Mesh> &meshes, const PackingOptions &o, const PackingResult &res) {
    if(res.placements.size() != meshes.size()) throw runtime_error("Invalid placement count");
    State s = make_state(meshes, res.placements);
    const bool height_mode = o.objective == Objective::height;
    const double ceil = height_mode ? res.height : o.size.z;
    const double eps = 1e-9 * max({o.size.x, o.size.y, ceil});
    if(height_mode && (res.bin_count != 1 || !isfinite(ceil) || abs(top(s) - ceil) > eps))
        throw runtime_error("Internal error: incorrect occupied height");
    const double eps_x = height_mode ? 1e-9 * o.size.x : eps;
    const double eps_y = height_mode ? 1e-9 * o.size.y : eps;
    for(size_t i = 0; i < meshes.size(); i++) {
        const auto &b = s.boxes[i];
        if(res.placements[i].bin >= res.bin_count || b.min.x < -eps_x || b.min.y < -eps_y || b.min.z < -eps ||
           b.max.x > o.size.x + eps_x || b.max.y > o.size.y + eps_y || b.max.z > ceil + eps)
            throw runtime_error("Internal error: placement outside container");
        for(size_t j = 0; j < i; j++)
            if(conflict(meshes, s, i, j, o.gap)) throw runtime_error("Internal error: output violates mesh clearance");
    }
}

double bin_stride(const PackingOptions &o) { return o.size.x + max(o.gap, o.size.x * 0.1); }
