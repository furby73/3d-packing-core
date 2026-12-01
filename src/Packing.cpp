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

namespace {
using Clock = std::chrono::steady_clock;
struct Oriented {
    Vec3 rotation;
    Mat3 matrix;
    AABB box;
};
struct State {
    std::vector<Placement> placements;
    std::vector<Mat3> matrices;
    std::vector<AABB> boxes;
};

bool fits(const AABB &box, const Vec3 &size) {
    const Vec3 e = box.max - box.min;
    return e.x <= size.x * (1 + 1e-10) && e.y <= size.y * (1 + 1e-10) &&
           (size.z == 0 || e.z <= size.z * (1 + 1e-10));
}
Oriented orient(const Mesh &mesh, const Vec3 &rotation) {
    Oriented out;
    out.rotation = rotation;
    Transform t;
    t.rot = rotation;
    out.matrix = t.getMatrix();
    out.box = computeTightAABB(mesh, out.matrix, {0, 0, 0});
    return out;
}
void place(State &state, size_t i, size_t bin, const Oriented &o, const Vec3 &minimum) {
    state.placements[i] = {{minimum - o.box.min, o.rotation}, bin};
    state.matrices[i] = o.matrix;
    state.boxes[i].min = minimum;
    state.boxes[i].max = minimum + (o.box.max - o.box.min);
}

bool conflict(const std::vector<Mesh> &meshes, const State &s, size_t i, size_t j, double gap) {
    return s.placements[i].bin == s.placements[j].bin &&
           meshesConflict(meshes[i], s.matrices[i], s.placements[i].transform.pos, s.boxes[i], meshes[j], s.matrices[j],
                          s.placements[j].transform.pos, s.boxes[j], gap);
}

double height(const AABB &box) {
    return box.max.z - box.min.z;
}

double top(const State &state) {
    double z = 0;
    for (const auto &box : state.boxes)
        z = std::max(z, box.max.z);
    return z;
}

size_t normalizeBins(std::vector<Placement> &placements) {
    std::vector<size_t> ids;
    for (const auto &p : placements)
        ids.push_back(p.bin);
    std::sort(ids.begin(), ids.end());
    ids.erase(std::unique(ids.begin(), ids.end()), ids.end());
    for (auto &p : placements)
        p.bin = std::lower_bound(ids.begin(), ids.end(), p.bin) - ids.begin();
    return ids.size();
}

std::vector<double> coordinates(double size, double extent, int axis, const State &s, const std::vector<size_t> &placed,
                                size_t bin, double gap) {
    std::vector<double> out = {0, std::max(0.0, size - extent)};
    auto get = [axis](const Vec3 &v) { return axis == 0 ? v.x : axis == 1 ? v.y : v.z; };
    for (size_t j : placed)
        if (s.placements[j].bin == bin) {
            out.push_back(get(s.boxes[j].max) + gap);
            out.push_back(get(s.boxes[j].min) - extent - gap);
            // Same lower corner allows concave parts to interlock; geometry decides feasibility.
            out.push_back(get(s.boxes[j].min));
        }
    out.erase(
        std::remove_if(out.begin(), out.end(), [&](double v) { return v < 0 || v + extent > size + 1e-10 * size; }),
        out.end());
    std::sort(out.begin(), out.end());
    out.erase(std::unique(out.begin(), out.end()), out.end());
    return out;
}

State makeState(const std::vector<Mesh> &meshes, const std::vector<Placement> &placements) {
    State s;
    s.placements = placements;
    s.matrices.resize(meshes.size());
    s.boxes.resize(meshes.size());
    for (size_t i = 0; i < meshes.size(); ++i) {
        s.matrices[i] = placements[i].transform.getMatrix();
        s.boxes[i] = computeTightAABB(meshes[i], s.matrices[i], placements[i].transform.pos);
    }
    return s;
}

using Overlaps = std::vector<std::pair<size_t, size_t>>;

// Randomized constructive search with bounded backtracking. Every prefix is
// feasible. Frames retain untried placements so a dead end can undo up to three
// insertions before restarting with a new order. There is no temperature, energy
// objective, or acceptance of colliding placements.
bool constructAttempt(const std::vector<Mesh> &meshes, const PackingOptions &o,
                      const std::vector<std::vector<Oriented>> &orientations, State &state, size_t target,
                      std::mt19937 &rng, const std::function<bool()> &expired, PackingResult &stats,
                      const std::function<void()> &report) {
    struct Candidate {
        size_t bin;
        size_t rotation;
        Vec3 minimum;
    };
    struct Frame {
        std::vector<Oriented> rotations;
        std::vector<Candidate> candidates;
        size_t next = 0;
    };
    const size_t n = meshes.size();
    std::uniform_real_distribution<double> unit(0, 1), angle(-180, 180);
    while (!expired()) {
        ++stats.restarts;
        std::vector<size_t> order(n);
        std::iota(order.begin(), order.end(), 0);
        std::vector<double> priority(n);
        for (size_t i = 0; i < n; ++i)
            priority[i] = orientations[i][0].box.volume() * (0.5 + unit(rng));
        if (stats.restarts % 3 == 0)
            std::shuffle(order.begin(), order.end(), rng);
        else
            std::stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) { return priority[a] > priority[b]; });
        std::vector<size_t> placed;
        std::vector<Frame> frames(n);
        size_t depth = 0, furthest = 0, backtracks = 0;
        while (!expired()) {
            const size_t i = order[depth];
            auto &frame = frames[depth];
            if (frame.candidates.empty()) {
                auto &rotations = frame.rotations;
                rotations = orientations[i];
                // Like annealing, allow free rotations as well as the shared 24
                // axis orientations. Tight bounds are computed on the actual mesh.
                for (int j = 0; !o.orthogonalOnly && j < 2 && !expired(); ++j) {
                    auto r = orient(meshes[i], {angle(rng), angle(rng), angle(rng)});
                    if (fits(r.box, o.size))
                        rotations.push_back(r);
                }
                std::shuffle(rotations.begin(), rotations.end(), rng);
                size_t usedBins = 0;
                for (size_t j : placed)
                    usedBins = std::max(usedBins, state.placements[j].bin + 1);
                // Empty containers are interchangeable: try only the first empty one.
                const size_t allowedBins = std::min(target, usedBins + 1);
                for (size_t bin = 0; bin < allowedBins && !expired(); ++bin) {
                    for (size_t k = 0; k < rotations.size(); ++k) {
                        const auto &r = rotations[k];
                        if (expired())
                            break;
                        const Vec3 e = r.box.max - r.box.min;
                        auto xs = coordinates(o.size.x, e.x, 0, state, placed, bin, o.gap);
                        auto ys = coordinates(o.size.y, e.y, 1, state, placed, bin, o.gap);
                        auto zs = coordinates(o.size.z, e.z, 2, state, placed, bin, o.gap);
                        if (xs.empty() || ys.empty() || zs.empty())
                            continue;
                        const size_t count = xs.size() * ys.size() * zs.size();
                        std::vector<Vec3> points;
                        if (count <= 96) {
                            for (double z : zs)
                                for (double y : ys)
                                    for (double x : xs)
                                        points.push_back({x, y, z});
                        } else {
                            points.push_back({0, 0, 0});
                            for (int j = 0; j < 95; ++j)
                                points.push_back({xs[rng() % xs.size()], ys[rng() % ys.size()], zs[rng() % zs.size()]});
                        }
                        // A few near-face positions allow nesting when tight
                        // bounding boxes overlap. Geometry still decides validity.
                        for (int j = 0; j < 8; ++j) {
                            const Vec3 p = points[rng() % points.size()];
                            points.push_back(
                                {std::clamp(p.x + (unit(rng) - 0.5) * e.x, 0.0, std::max(0.0, o.size.x - e.x)),
                                 std::clamp(p.y + (unit(rng) - 0.5) * e.y, 0.0, std::max(0.0, o.size.y - e.y)),
                                 std::clamp(p.z + (unit(rng) - 0.5) * e.z, 0.0, std::max(0.0, o.size.z - e.z))});
                        }
                        for (const auto &p : points)
                            if (o.objective == PackingObjective::BinCount || p.z + e.z < o.size.z)
                                frame.candidates.push_back({bin, k, p});
                    }
                }
                // Greedy compactness with seeded perturbation: different restarts
                // try different corners, orientations and container assignments.
                std::shuffle(frame.candidates.begin(), frame.candidates.end(), rng);
                if (o.objective == PackingObjective::Height || stats.restarts % 3 != 0)
                    std::stable_sort(frame.candidates.begin(), frame.candidates.end(),
                                     [&](const Candidate &a, const Candidate &b) {
                                         auto score = [&](const Candidate &c) {
                                             if (o.objective == PackingObjective::Height)
                                                 return c.minimum.z + height(rotations[c.rotation].box);
                                             return c.bin * 3.0 + c.minimum.x / o.size.x + c.minimum.y / o.size.y +
                                                    c.minimum.z / o.size.z;
                                         };
                                         return score(a) < score(b);
                                     });
            }
            bool found = false;
            while (frame.next < frame.candidates.size() && !expired()) {
                const auto &candidate = frame.candidates[frame.next++];
                place(state, i, candidate.bin, frame.rotations[candidate.rotation], candidate.minimum);
                ++stats.iterations;
                found = true;
                for (size_t j : placed)
                    if (conflict(meshes, state, i, j, o.gap)) {
                        found = false;
                        break;
                    }
                if (found)
                    break;
            }
            if (found) {
                placed.push_back(i);
                if (++depth == n)
                    return true;
                furthest = std::max(furthest, depth);
                if (depth < n)
                    frames[depth] = {};
            } else {
                frames[depth] = {};
                if (depth == 0 || furthest - depth >= 3 || ++backtracks > 32)
                    break;
                --depth;
                placed.pop_back();
            }
            report();
        }
    }
    return false;
}

// A complete shelf layout is available even when the time budget expires during initialization.
size_t shelfSeed(State &state, const PackingOptions &o, const std::vector<std::vector<Oriented>> &poses) {
    Vec3 next{};
    double rowEnd = 0, layerTop = 0;
    size_t bin = 0;
    double spacing = o.gap;
    if (spacing == 0)
        for (const auto &part : poses)
            if (part.front().box.volume() == 0) {
                spacing = 1e-12 * std::max(o.size.x, o.size.y);
                break;
            }
    for (size_t i = 0; i < poses.size(); ++i) {
        const auto &pose = poses[i].front();
        const Vec3 e = pose.box.max - pose.box.min;
        if (next.x > 0 && next.x + e.x > o.size.x * (1 + 1e-10)) {
            next.x = 0;
            next.y = rowEnd + spacing;
        }
        if (next.y > 0 && next.y + e.y > o.size.y * (1 + 1e-10)) {
            next = {0, 0, layerTop + spacing};
            rowEnd = 0;
        }
        if (o.size.z > 0 && next.z + e.z > o.size.z * (1 + 1e-10)) {
            ++bin;
            next = {};
            rowEnd = layerTop = 0;
        }
        place(state, i, bin, pose, next);
        rowEnd = std::max(rowEnd, state.boxes[i].max.y);
        layerTop = std::max(layerTop, state.boxes[i].max.z);
        next.x += e.x + spacing;
    }
    return bin + 1;
}

// Split every intersected empty cuboid. The six possible residuals overlap:
// this retains holes spanning more than one previous cut. Keep only maximal boxes.
void occupy(std::vector<AABB> &spaces, const AABB &used) {
    std::vector<AABB> remaining, cut;
    for (const AABB &s : spaces) {
        if (s.max.x <= used.min.x || used.max.x <= s.min.x || s.max.y <= used.min.y || used.max.y <= s.min.y ||
            s.max.z <= used.min.z || used.max.z <= s.min.z) {
            remaining.push_back(s);
            continue;
        }
        for (double Vec3::*axis : {&Vec3::x, &Vec3::y, &Vec3::z}) {
            if (used.min.*axis > s.min.*axis) {
                AABB part = s;
                part.max.*axis = used.min.*axis;
                cut.push_back(part);
            }
            if (used.max.*axis < s.max.*axis) {
                AABB part = s;
                part.min.*axis = used.max.*axis;
                cut.push_back(part);
            }
        }
    }
    // An old, untouched maximal box cannot be contained by a newly cut box.
    std::sort(cut.begin(), cut.end(), [](const AABB &a, const AABB &b) { return a.volume() > b.volume(); });
    for (const AABB &s : cut) {
        if (std::none_of(remaining.begin(), remaining.end(),
                         [&](const AABB &r) { return r.contains(s.min) && r.contains(s.max); }))
            remaining.push_back(s);
    }
    spaces = std::move(remaining);
}

// Select the lowest placement certified by the current empty cuboids.
const Oriented *lowestSpace(const std::vector<AABB> &spaces, const std::vector<Oriented> &poses, double gap, Vec3 &at) {
    const Vec3 padding{gap, gap, gap};
    const Oriented *chosen = nullptr;
    std::tuple<double, double, double, double> bestScore;
    for (const auto &space : spaces) {
        const Vec3 room = space.max - space.min;
        for (const auto &pose : poses) {
            const Vec3 e = pose.box.max - pose.box.min + padding;
            if (e.x > room.x || e.y > room.y || e.z > room.z)
                continue;
            auto score = std::make_tuple(space.min.z + e.z, space.min.y, space.min.x, room.x - e.x);
            if (!chosen || score < bestScore) {
                chosen = &pose;
                bestScore = score;
                at = space.min;
            }
        }
    }
    return chosen;
}

// Build a feasible incumbent from actual empty spaces before the mesh search.
// Inflating the positive sides of every box and of the container gives part-to-part
// clearance while still allowing an original part to touch either wall.
void packEmptySpaces(const PackingOptions &o, const std::vector<std::vector<Oriented>> &poses,
                     const std::vector<size_t> &order, State &state, PackingResult &best,
                     const std::function<bool()> &expired) {
    const Vec3 padding{o.gap, o.gap, o.gap};
    const bool open = o.size.z == 0;
    const AABB empty{{0, 0, 0}, Vec3{o.size.x, o.size.y, open ? best.occupiedHeight : o.size.z} + padding};
    std::vector<std::vector<AABB>> bins;
    State trial = state;
    for (size_t i : order) {
        Vec3 at{};
        size_t bin = 0;
        const Oriented *chosen = nullptr;
        for (; bin < best.binCount; ++bin) {
            if (expired()) {
                best.baselineTimedOut = true;
                return;
            }
            const bool fresh = bin == bins.size();
            if (fresh)
                bins.push_back({empty});
            chosen = lowestSpace(bins[bin], poses[i], o.gap, at);
            if (chosen)
                break;
            if (fresh)
                return;
        }
        if (!chosen)
            return;
        place(trial, i, bin, *chosen, at);
        const AABB &box = trial.boxes[i];
        occupy(bins[bin], {box.min, box.max + padding});
    }
    const double z = top(trial);
    if (bins.size() < best.binCount || (bins.size() == best.binCount && z < best.occupiedHeight)) {
        best.binCount = bins.size();
        best.occupiedHeight = z;
        state = std::move(trial);
    }
}

// Lower pieces even when another piece pins the maximum height. Reconstruct from
// the best complete placement: the search may have ended on a rejected candidate.
void compactHeight(const std::vector<Mesh> &meshes, const PackingOptions &o,
                   const std::vector<std::vector<Oriented>> &poses, PackingResult &best,
                   const std::function<double()> &elapsed) {
    const double gap = o.gap;
    auto expired = [&] { return elapsed() >= o.seconds; };
    State state = makeState(meshes, best.placements);
    std::vector<size_t> order(meshes.size());
    std::iota(order.begin(), order.end(), 0);
    // Remove one high part at a time and search every maximal empty cuboid
    // left by the others. This can lower the incumbent without rebuilding it.
    std::stable_sort(order.begin(), order.end(),
                     [&](size_t a, size_t b) { return state.boxes[a].max.z > state.boxes[b].max.z; });
    const Vec3 padding{gap, gap, gap};
    for (size_t i : order) {
        if (elapsed() >= 0.98 * o.seconds)
            break;
        const AABB previous = state.boxes[i];
        if (previous.max.z <= height(poses[i].front().box) || previous.volume() == 0)
            continue;
        std::vector<AABB> spaces{{{0, 0, 0}, Vec3{o.size.x, o.size.y, previous.max.z} + padding}};
        for (size_t j = 0; j < meshes.size(); ++j) {
            if (j != i)
                occupy(spaces, {state.boxes[j].min, state.boxes[j].max + padding});
            if (elapsed() >= 0.98 * o.seconds)
                break;
        }
        if (elapsed() >= 0.98 * o.seconds)
            break;
        Vec3 at;
        const Oriented *choice = lowestSpace(spaces, poses[i], gap, at);
        if (choice && at.z + height(choice->box) < previous.max.z - 1e-10 * previous.max.z) {
            const Placement saved = state.placements[i];
            const Mat3 matrix = state.matrices[i];
            place(state, i, 0, *choice, at);
            if (std::any_of(order.begin(), order.end(),
                            [&](size_t j) { return i != j && conflict(meshes, state, i, j, gap); })) {
                state.boxes[i] = previous;
                state.placements[i] = saved;
                state.matrices[i] = matrix;
            }
        }
    }
    std::stable_sort(order.begin(), order.end(),
                     [&](size_t a, size_t b) { return state.boxes[a].min.z < state.boxes[b].min.z; });
    for (size_t i : order) {
        if (expired())
            break;
        const AABB old = state.boxes[i];
        if (old.min.z <= 0)
            continue;
        const double originalZ = state.placements[i].transform.pos.z;
        std::vector<size_t> near;
        std::vector<double> levels{0};
        for (size_t j = 0; j < meshes.size(); ++j) {
            const AABB &b = state.boxes[j];
            if (i == j || b.min.x > old.max.x + gap || old.min.x > b.max.x + gap || b.min.y > old.max.y + gap ||
                old.min.y > b.max.y + gap || b.min.z > old.max.z + gap)
                continue;
            near.push_back(j);
            if (b.max.z + gap < old.min.z)
                levels.push_back(b.max.z + gap);
        }
        std::sort(levels.begin(), levels.end());
        levels.erase(std::unique(levels.begin(), levels.end()), levels.end());
        for (double z : levels) {
            if (expired())
                break;
            const double drop = old.min.z - z;
            state.boxes[i].min.z = z;
            state.boxes[i].max.z = old.max.z - drop;
            state.placements[i].transform.pos.z = originalZ - drop;
            if (std::none_of(near.begin(), near.end(), [&](size_t j) { return conflict(meshes, state, i, j, gap); }))
                break;
            state.boxes[i] = old;
            state.placements[i].transform.pos.z = originalZ;
        }
    }
    best.occupiedHeight = top(state);
    best.placements = std::move(state.placements);
}

// First component ranks legal outputs. The second is the geometric part of the Metropolis energy.
struct Cost {
    double objective;
    double energy;
    size_t focus;
};

Cost packingCost(const PackingOptions &o, const State &state, double scale, std::vector<size_t> &loads) {
    const size_t n = state.boxes.size();
    size_t focus = 0;
    if (o.objective == PackingObjective::Height) {
        double sum = 0;
        for (size_t i = 0; i < n; ++i) {
            sum += state.boxes[i].max.z;
            if (state.boxes[i].max.z > state.boxes[focus].max.z)
                focus = i;
        }
        const double maximum = state.boxes[focus].max.z;
        return {maximum, maximum + sum / n, focus};
    }
    std::fill(loads.begin(), loads.end(), 0);
    for (const Placement &p : state.placements)
        ++loads[p.bin];
    auto load = [&](size_t i) { return loads[state.placements[i].bin]; };
    for (size_t i = 1; i < n; ++i) {
        if (load(i) < load(focus) || (load(i) == load(focus) && state.boxes[i].max.z > state.boxes[focus].max.z))
            focus = i;
    }
    const double bins = std::count_if(loads.begin(), loads.end(), [](size_t count) { return count > 0; });
    const double fraction = bins > 1 ? static_cast<double>(load(focus)) / n : 0;
    return {bins, scale * (bins + fraction), focus};
}

double santaCurve(double progress) {
    const double tail = std::pow(1.0 - std::abs(progress - 0.5), 16);
    const double right = 1.0 / (1.0 + tail);
    return progress < 0.5 ? 1.0 - right : right;
}

// Both objectives start feasible and keep the best feasible placement seen during the walk.
void anneal(const std::vector<Mesh> &meshes, const PackingOptions &o, const std::vector<std::vector<Oriented>> &poses,
            State &state, size_t slots, double goal, double scale, std::mt19937 &rng,
            const std::function<double()> &elapsed, const std::function<void()> &report,
            PackingResult &stats) {
    const size_t n = meshes.size();
    std::uniform_real_distribution<double> unit(0, 1), angle(-180, 180);
    std::vector<size_t> loads(slots);
    Cost current = packingCost(o, state, scale, loads);
    State best = state;
    Overlaps overlaps, nextOverlaps;
    Cost bestCost = current;
    const double start = elapsed();
    double totalBoxVolume = 0.0;
    for (const AABB &box : state.boxes)
        totalBoxVolume += box.volume();
    const double typicalSize = totalBoxVolume > 0 ? std::cbrt(totalBoxVolume / n) : scale;
    const double low = santaCurve(0.0), high = santaCurve(1.0);
    const double referenceTemperature = 0.025 * scale;
    const double t0 = o.startTemperature.value_or(referenceTemperature);
    // One part's contribution to mean height scales as 1/n. Use that scale to finish cold
    // even when a caller chooses a very hot start.
    const double finalTemperature = o.endTemperature.value_or(std::min(t0, referenceTemperature / (20.0 * n)));
    const double endToStart = finalTemperature / t0;
    const double logHot = std::log(t0), logCold = std::log(finalTemperature);
    size_t iterationsSinceBest = 0;
    while (bestCost.objective > goal && elapsed() < o.seconds) {
        ++stats.iterations;
        report();
        if (++iterationsSinceBest > 12 * n) {
            state = best;
            overlaps.clear();
            current = bestCost;
            iterationsSinceBest = 0;
            ++stats.restarts;
        }
        size_t i = unit(rng) < 0.4 ? current.focus : rng() % n;
        if (!overlaps.empty() && unit(rng) < 0.8) {
            const auto &pair = overlaps[rng() % overlaps.size()];
            i = rng() % 2 ? pair.first : pair.second;
        }
        const Placement old = state.placements[i];
        const AABB oldBox = state.boxes[i];
        const Mat3 oldMatrix = state.matrices[i];
        Oriented pose{old.transform.rot, oldMatrix, {oldBox.min - old.transform.pos, oldBox.max - old.transform.pos}};
        size_t bin = old.bin;
        Vec3 pos = oldBox.min;
        if (unit(rng) < 0.5) {
            double Vec3::*axes[] = {&Vec3::x, &Vec3::y, &Vec3::z};
            const auto axis = axes[rng() % 3];
            const double step = (oldBox.max - oldBox.min).*axis;
            pos.*axis += step * (unit(rng) - unit(rng));
        } else {
            bin = slots == 1 ? 0 : rng() % slots;
            const Vec3 padding{o.gap, o.gap, o.gap};
            const double ceiling = o.size.z > 0 ? o.size.z : oldBox.max.z;
            if (rng() % 2) {
                pose = o.orthogonalOnly || rng() % 2 ? poses[i][rng() % poses[i].size()]
                                                     : orient(meshes[i], {angle(rng), angle(rng), angle(rng)});
                if (!fits(pose.box, o.size))
                    continue;
            }
            const Vec3 size = pose.box.max - pose.box.min;
            const auto fixedAxis = rng() % 2 ? &Vec3::x : &Vec3::y;
            const double room = std::max(0.0, o.size.*fixedAxis - size.*fixedAxis);
            const double stripStart = std::clamp(oldBox.min.*fixedAxis, 0.0, room);
            const double stripWidth = size.*fixedAxis + o.gap;
            // Within one bin keep a horizontal coordinate. A transfer can use the whole destination.
            const bool sameBin = bin == old.bin;
            AABB region{{0, 0, 0}, Vec3{o.size.x, o.size.y, ceiling} + padding};
            if (sameBin)
                region.max.*fixedAxis = stripWidth;
            std::vector<AABB> spaces{region};
            for (size_t j = 0; j < n; ++j) {
                if (j == i || state.placements[j].bin != bin)
                    continue;
                AABB obstacle{state.boxes[j].min, state.boxes[j].max + padding};
                if (sameBin) {
                    if (obstacle.min.*fixedAxis >= stripStart + stripWidth || obstacle.max.*fixedAxis <= stripStart ||
                        obstacle.min.z >= ceiling)
                        continue;
                    obstacle.min.*fixedAxis = 0;
                    obstacle.max.*fixedAxis = stripWidth;
                }
                occupy(spaces, obstacle);
            }
            const Oriented *fit = sameBin ? nullptr : lowestSpace(spaces, poses[i], o.gap, pos);
            if (fit)
                pose = *fit;
            else if (!lowestSpace(spaces, {pose}, o.gap, pos))
                continue;
            if (sameBin)
                pos.*fixedAxis = stripStart;
        }
        const Vec3 e = pose.box.max - pose.box.min;
        pos.x = std::clamp(pos.x, 0.0, std::max(0.0, o.size.x - e.x));
        pos.y = std::clamp(pos.y, 0.0, std::max(0.0, o.size.y - e.y));
        pos.z = std::max(0.0, pos.z);
        if (o.size.z > 0)
            pos.z = std::min(pos.z, std::max(0.0, o.size.z - e.z));
        place(state, i, bin, pose, pos);
        const Cost next = packingCost(o, state, scale, loads);
        const double progress = std::clamp((elapsed() - start) / (o.seconds - start), 0.0, 1.0);
        double temperature;
        if (o.cooling == CoolingSchedule::Geometric) {
            temperature = std::exp((1 - progress) * logHot + progress * logCold);
        } else {
            temperature = progress == 0 ? t0 : finalTemperature / (progress + (1 - progress) * endToStart);
        }
        const double pairPenalty = typicalSize * ((santaCurve(progress) - low) / (high - low));
        const double limit = -temperature * std::log1p(-unit(rng));
        nextOverlaps.clear();
        for (const auto &pair : overlaps)
            if (pair.first != i && pair.second != i)
                nextOverlaps.push_back(pair);
        const double geometryChange = next.energy - current.energy;
        auto energyChange = [&]() {
            const double deltaPairs = static_cast<double>(nextOverlaps.size()) - static_cast<double>(overlaps.size());
            return geometryChange + pairPenalty * deltaPairs;
        };
        const bool improvesBest = std::tie(next.objective, next.energy) < std::tie(bestCost.objective, bestCost.energy);
        double change = energyChange();
        for (size_t j = 0; j < n; ++j) {
            // Further contacts can only worsen acceptance and incumbent rank.
            if (change > limit && (!nextOverlaps.empty() || !improvesBest))
                break;
            if (j != i && conflict(meshes, state, i, j, o.gap)) {
                nextOverlaps.emplace_back(i, j);
                change = energyChange();
            }
        }
        if (nextOverlaps.empty() && improvesBest) {
            best = state;
            bestCost = next;
            if (o.objective == PackingObjective::BinCount)
                stats.binCount = static_cast<size_t>(next.objective);
            iterationsSinceBest = 0;
        }
        if (change <= limit) {
            overlaps.swap(nextOverlaps);
            current = next;
        } else {
            state.placements[i] = old;
            state.boxes[i] = oldBox;
            state.matrices[i] = oldMatrix;
        }
    }
    state = std::move(best);
}

} // namespace

PackingResult packMeshes(const std::vector<Mesh> &meshes, const PackingOptions &o, const ProgressCallback &progress) {
    if (meshes.empty())
        throw std::invalid_argument("At least one mesh is required");
    if (o.startTemperature && (!std::isfinite(*o.startTemperature) || *o.startTemperature <= 0))
        throw std::invalid_argument("Starting temperature must be positive and finite");
    if (o.endTemperature && (!std::isfinite(*o.endTemperature) || *o.endTemperature <= 0))
        throw std::invalid_argument("Ending temperature must be positive and finite");
    const bool heightMode = o.objective == PackingObjective::Height;
    if (!std::isfinite(o.size.x) || !std::isfinite(o.size.y) || !std::isfinite(o.size.z) || o.size.x <= 0 ||
        o.size.y <= 0 || (heightMode ? o.size.z != 0 : o.size.z <= 0) || !std::isfinite(o.gap) || o.gap < 0 ||
        !std::isfinite(o.seconds) || o.seconds <= 0)
        throw std::invalid_argument("Invalid container dimensions, gap or time limit");
    const auto preparationStart = Clock::now();
    const size_t n = meshes.size();
    std::mt19937 rng(o.seed);
    std::uniform_real_distribution<double> angle(-180, 180);
    std::vector<std::vector<Oriented>> orientations(n);
    // Prepare fitting orientations and the initial state for the selected objective.
    // Preprocessing is outside the improvement time budget, like loading/BVH building.
    State baseline;
    baseline.placements.resize(n);
    baseline.matrices.resize(n);
    baseline.boxes.resize(n);
    for (size_t i = 0; i < n; ++i) {
        for (int x = 0; x < 4; ++x)
            for (int y = 0; y < 4; ++y)
                for (int z = 0; z < 4; ++z) {
                    Oriented candidate = orient(meshes[i], {90.0 * x, 90.0 * y, 90.0 * z});
                    if (!fits(candidate.box, o.size))
                        continue;
                    bool duplicate = false;
                    for (const auto &old : orientations[i]) {
                        double delta = 0;
                        for (int r = 0; r < 3; ++r)
                            for (int c = 0; c < 3; ++c)
                                delta += std::abs(old.matrix.m[r][c] - candidate.matrix.m[r][c]);
                        if (delta < 1e-9) {
                            duplicate = true;
                            break;
                        }
                    }
                    if (!duplicate)
                        orientations[i].push_back(candidate);
                }
        if (orientations[i].empty() && !o.orthogonalOnly) {
            for (int attempt = 0; attempt < 1024; ++attempt) {
                auto candidate = orient(meshes[i], {angle(rng), angle(rng), angle(rng)});
                if (fits(candidate.box, o.size)) {
                    orientations[i].push_back(candidate);
                    break;
                }
            }
        }
        if (orientations[i].empty())
            throw std::runtime_error("No fitting orientation found for input " + std::to_string(i + 1) +
                                     "; increase the container dimensions or pre-orient the model");
        auto &poses = orientations[i];
        auto lowest = std::min_element(poses.begin(), poses.end(), [](const Oriented &a, const Oriented &b) {
            return height(a.box) < height(b.box);
        });
        std::iter_swap(poses.begin(), lowest);
    }
    const auto start = Clock::now();
    auto elapsed = [&]() { return std::chrono::duration<double>(Clock::now() - start).count(); };
    PackingResult best;
    best.preparationSeconds = std::chrono::duration<double>(start - preparationStart).count();
    best.binCount = shelfSeed(baseline, o, orientations);
    best.occupiedHeight = best.baselineHeight = top(baseline);
    double lowestAxisHeight = 0;
    for (const auto &part : orientations)
        lowestAxisHeight = std::max(lowestAxisHeight, height(part.front().box));
    // The shortest right-angle pose is only a lower bound when rotations are restricted.
    const double heightBound = o.orthogonalOnly ? lowestAxisHeight : 0;
    double scale = std::max({lowestAxisHeight, o.gap, best.baselineHeight / n});
    if (scale == 0)
        scale = std::min(o.size.x, o.size.y);
    if (o.endTemperature && *o.endTemperature > o.startTemperature.value_or(0.025 * scale))
        throw std::invalid_argument("Ending temperature must not exceed the starting temperature");
    int lastPercent = -1;
    size_t lastTarget = 0;
    auto report = [&](size_t target, bool done = false) {
        const int percent = done ? 100 : static_cast<int>(std::min(99.0, 100 * elapsed() / o.seconds));
        if (progress && (percent != lastPercent || target != lastTarget)) {
            lastPercent = percent;
            lastTarget = target;
            progress(percent, best.binCount, target);
        }
    };
    report(0);
    const bool solidBoxes = std::none_of(orientations.begin(), orientations.end(),
                                         [](const auto &part) { return part.front().box.volume() == 0; });
    if (solidBoxes && (heightMode ? best.occupiedHeight > heightBound : best.binCount > 1)) {
        std::vector<size_t> order(n);
        std::iota(order.begin(), order.end(), 0);
        std::stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) {
            return orientations[a].front().box.volume() > orientations[b].front().box.volume();
        });
        packEmptySpaces(o, orientations, order, baseline, best, [&]() { return elapsed() >= o.seconds; });
        report(0);
    }
    best.baselineSeconds = elapsed();
    best.baselineBinCount = best.binCount;
    best.placements = baseline.placements;
    const size_t slots = best.binCount;
    if (o.algorithm == PackingAlgorithm::Anneal) {
        const double goal = heightMode ? heightBound : 1;
        if (heightMode || slots == 1 || elapsed() < o.seconds) {
            best.attemptedBinCounts.push_back(slots);
            report(slots);
            anneal(meshes, o, orientations, baseline, slots, goal, scale, rng, elapsed, [&]() { report(slots); }, best);
            best.placements = std::move(baseline.placements);
            best.binCount = normalizeBins(best.placements);
            best.occupiedHeight = top(baseline);
        } else {
            best.usedFallback = true;
        }
    } else if (heightMode) {
        best.attemptedBinCounts.push_back(1);
        auto tick = [&]() { report(1); };
        tick();
        auto searchUntil = [&](double until) {
            auto expired = [&]() { return elapsed() >= until; };
            while (best.occupiedHeight > heightBound && !expired()) {
                PackingOptions search = o;
                search.size.z = best.occupiedHeight;
                if (!constructAttempt(meshes, search, orientations, baseline, 1, rng, expired, best, tick))
                    break;
                best.occupiedHeight = top(baseline);
                best.placements = baseline.placements;
            }
        };
        searchUntil(0.90 * o.seconds);
        if (elapsed() < o.seconds) {
            compactHeight(meshes, o, orientations, best, elapsed);
            searchUntil(o.seconds);
        }
    } else {
        for (size_t target = 1; target <= slots; ++target) {
            best.attemptedBinCounts.push_back(target);
            auto tick = [&]() { report(target); };
            tick();
            if (target == slots)
                break;
            const double now = elapsed();
            const double deadline = now + std::max(0.0, o.seconds - now) / (slots - target);
            if (constructAttempt(meshes, o, orientations, baseline, target, rng, [&]() { return elapsed() >= deadline; },
                                 best, tick)) {
                best.placements = baseline.placements;
                best.binCount = normalizeBins(best.placements);
                break;
            }
            if (elapsed() >= o.seconds && target + 1 < slots) {
                best.usedFallback = true;
                break;
            }
        }
    }
    if (heightMode)
        best.usedFallback = best.occupiedHeight == best.baselineHeight && best.occupiedHeight > heightBound;
    best.searchSeconds = elapsed();
    validatePacking(meshes, o, best);
    report(lastTarget, true);
    return best;
}

void validatePacking(const std::vector<Mesh> &meshes, const PackingOptions &o, const PackingResult &result) {
    if (result.placements.size() != meshes.size())
        throw std::runtime_error("Invalid placement count");
    State state = makeState(meshes, result.placements);
    const bool heightMode = o.objective == PackingObjective::Height;
    const double ceiling = heightMode ? result.occupiedHeight : o.size.z;
    const double eps = 1e-9 * std::max({o.size.x, o.size.y, ceiling});
    if (heightMode && (result.binCount != 1 || !std::isfinite(ceiling) || std::abs(top(state) - ceiling) > eps))
        throw std::runtime_error("Internal error: incorrect occupied height");
    const double epsX = heightMode ? 1e-9 * o.size.x : eps;
    const double epsY = heightMode ? 1e-9 * o.size.y : eps;
    for (size_t i = 0; i < meshes.size(); ++i) {
        const auto &b = state.boxes[i];
        if (result.placements[i].bin >= result.binCount || b.min.x < -epsX || b.min.y < -epsY || b.min.z < -eps ||
            b.max.x > o.size.x + epsX || b.max.y > o.size.y + epsY || b.max.z > ceiling + eps)
            throw std::runtime_error("Internal error: placement outside container");
        for (size_t j = 0; j < i; ++j)
            if (conflict(meshes, state, i, j, o.gap))
                throw std::runtime_error("Internal error: output violates mesh clearance");
    }
}

double binDisplayStride(const PackingOptions &options) {
    return options.size.x + std::max(options.gap, options.size.x * 0.1);
}
