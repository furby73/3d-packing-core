#include <iostream>
#include <stdexcept>

#include "Collisions.h"
#include "Packing.h"

using namespace std;

void require(bool ok, const char *msg) {
    if(!ok) throw runtime_error(msg);
}

void add_box(Mesh &mesh, Vec3 lo, Vec3 hi) {
    const int base = mesh.vertices.size();
    mesh.vertices.insert(mesh.vertices.end(), {{lo.x, lo.y, lo.z},
                                               {hi.x, lo.y, lo.z},
                                               {lo.x, hi.y, lo.z},
                                               {hi.x, hi.y, lo.z},
                                               {lo.x, lo.y, hi.z},
                                               {hi.x, lo.y, hi.z},
                                               {lo.x, hi.y, hi.z},
                                               {hi.x, hi.y, hi.z}});
    const int f[] = {0, 3, 1, 0, 2, 3, 4, 5, 7, 4, 7, 6, 0, 1, 5, 0, 5, 4,
                     2, 6, 7, 2, 7, 3, 0, 4, 6, 0, 6, 2, 1, 3, 7, 1, 7, 5};
    for(int i : f) mesh.indices.push_back(base + i);
}

Mesh box(Vec3 lo, Vec3 hi) {
    Mesh m;
    add_box(m, lo, hi);
    build_bvh(m);
    return m;
}

bool collision(const Mesh &a, const Mesh &b, Vec3 pos, double gap, Vec3 rot = {0, 0, 0}) {
    Transform t;
    t.rot = rot;
    const Mat3 r = t.matrix(), id = Transform{}.matrix();
    return meshes_conflict(a, id, {0, 0, 0}, tight_aabb(a, id, {0, 0, 0}), b, r, pos, tight_aabb(b, r, pos), gap);
}

vector<Mesh> cubes(int n) {
    vector<Mesh> res;
    for(int i = 0; i < n; i++) res.push_back(box({0, 0, 0}, {1, 1, 1}));
    return res;
}

int main() {
    try {
        auto outer = box({-1, -1, -1}, {1, 1, 1}), inner = box({-.1, -.1, -.1}, {.1, .1, .1});
        require(collision(outer, inner, {0, 0, 0}, 0), "Centered containment must not be missed at ray/edge hits");
        Mesh disconnected;
        add_box(disconnected, {10, 0, 0}, {11, 1, 1});
        add_box(disconnected, {.03, .02, .05}, {.1, .1, .1});
        build_bvh(disconnected);
        require(collision(outer, disconnected, {0, 0, 0}, 0), "Check every connected component for containment");
        {
            const auto enclosing = box({-21, -16, -11}, {21, 16, 11});
            const auto nested = box({-3, -4, -5}, {3, 4, 5});
            const Transform a{{10, 12, 14}, {270, 90, 0}};
            const Transform b{{nextafter(16.0, 0.0), 12, 14}, {90, 270, 0}};
            const Mat3 ra = a.matrix(), rb = b.matrix();
            const AABB ba = tight_aabb(enclosing, ra, a.pos), bb = tight_aabb(nested, rb, b.pos);
            require(meshes_conflict(enclosing, ra, a.pos, ba, nested, rb, b.pos, bb, 0) &&
                        meshes_conflict(nested, rb, b.pos, bb, enclosing, ra, a.pos, ba, 0),
                    "Flush rotated containment must be detected in either input order");
        }
        {
            Mesh a, b;
            a.vertices = {{0, 0, 0}, {2, 0, 0}, {0, 2, 0}};
            a.indices = {0, 1, 2};
            build_bvh(a);
            b.vertices = {{2, 2, 0}, {2, 1.1, 0}, {1.1, 2, 0}};
            b.indices = {0, 1, 2};
            build_bvh(b);
            require(!collision(a, b, {0, 0, 0}, 0), "Disjoint coplanar triangles must not collide");
            require(collision(a, a, {.1, .1, 0}, 0), "Overlapping coplanar triangles must collide");
            require(collision(a, a, {0, 0, .09}, .1), "Face-interior distance must enforce clearance");
            require(!collision(a, a, {0, 0, .11}, .1), "Sufficient parallel-face clearance must pass");
        }
        for(double s : {1e-4, 1.0, 1e4}) {
            auto cube = box({0, 0, 0}, {s, s, s});
            auto tiny = box({0, 0, 0}, {.2 * s, .2 * s, .2 * s});
            require(collision(cube, tiny, {(1 - 1e-12) * s, .6 * s, .3 * s}, 0, {0, 0, 180}),
                    "A nested solid with its sample vertex just inside an outer face must collide");
            require(!collision(cube, cube, {s, 0, 0}, 0), "Zero gap allows box face contact");
            require(collision(cube, cube, {.9 * s, 0, 0}, 0), "Overlapping cubes must collide");
            require(collision(cube, cube, {1.099 * s, 0, 0}, .1 * s), "Sub-threshold distance must collide");
            require(!collision(cube, cube, {1.1 * s, 0, 0}, .1 * s), "Exact requested gap must pass");
            require(!collision(cube, cube, {1.08 * s, 1.08 * s, 0}, .1 * s),
                    "Gap is Euclidean, not expanded AABB overlap");
            require(collision(cube, cube, {1.05 * s, 1.05 * s, 0}, .1 * s), "Edge-to-edge distance must enforce gap");
        }
        Mesh concave;
        add_box(concave, {-2, 0, 0}, {-1, 1, 1});
        add_box(concave, {1, 0, 0}, {2, 1, 1});
        add_box(concave, {-2, 2, 0}, {2, 3, 1});
        build_bvh(concave);
        auto middle = box({-.2, .3, .3}, {.2, .7, .7});
        require(!collision(concave, middle, {0, 0, 0}, .2),
                "Interlocking bounding boxes with clear surfaces must pass");
        Mesh shell;
        add_box(shell, {-2, -2, -2}, {2, 2, 2});
        const size_t cavity = shell.indices.size();
        add_box(shell, {-1, -1, -1}, {1, 1, 1});
        reverse(shell.indices.begin() + cavity, shell.indices.end());
        build_bvh(shell);
        require(!collision(shell, middle, {.8 - 1e-11, 0, 0}, 0),
                "A part inside a cavity with a small positive separation must remain legal");

        // Two L-shaped plates span more than half the bed on both axes: their boxes
        // must overlap to reach the one-layer height.
        vector<Mesh> plates(2);
        for(auto &p : plates) {
            add_box(p, {0, 0, 0}, {12, 2, 1});
            add_box(p, {0, 2, 0}, {2, 12, 1});
            build_bvh(p);
        }
        for(auto algo : {Algorithm::constructive, Algorithm::anneal}) {
            PackingOptions o{{18, 18, 0}, .25, .2, 42, algo, Objective::height};
            const auto res = pack_meshes(plates, o);
            require(abs(res.height - 1) < 1e-8, "Broad plates can share one layer with clearance");
            validate_packing(plates, o, res);
        }

        auto eight = cubes(8);
        PackingOptions o{{2, 2, 2}, 0, .1};
        auto res = pack_meshes(eight, o);
        require(res.bin_count == 1, "Eight unit cubes must fit exactly in one 2x2x2 bin");
        require(res.attempted_bin_counts == vector<size_t>{1}, "One greedy bin already attains the lower bound");
        validate_packing(eight, o, res);
        eight.push_back(box({0, 0, 0}, {1, 1, 1}));
        res = pack_meshes(eight, o);
        require(res.bin_count == 2, "Nine unit cubes need two 2x2x2 bins");
        require(res.attempted_bin_counts == vector<size_t>{2}, "Annealing starts with both greedy bins available");
        validate_packing(eight, o, res);

        auto four = cubes(4);
        o = {{2.1, 2.1, 1}, .1, .1};
        res = pack_meshes(four, o);
        require(res.bin_count == 1, "Four cubes with .1 gap must fit a 2.1x2.1x1 bin");
        validate_packing(four, o, res);
        o.gap = .11;
        res = pack_meshes(four, o);
        require(res.bin_count > 1, "Larger clearance must increase bin count when needed");
        validate_packing(four, o, res);

        auto three = cubes(3);
        o = {{1, 1, 1}, 0, .15};
        vector<size_t> reported;
        res = pack_meshes(three, o, [&](int, size_t, size_t target) {
            if(target && (reported.empty() || reported.back() != target)) reported.push_back(target);
        });
        require(res.bin_count == 3, "Three full-size parts require three containers");
        require(res.attempted_bin_counts == vector<size_t>{3}, "Run one search over the greedy bins");
        require(reported == res.attempted_bin_counts, "Progress must report the same bin limit as the manifest");
        require(!res.used_fallback, "A completed walk must return its feasible incumbent");
        validate_packing(three, o, res);

        vector<Mesh> brick;
        brick.push_back(box({0, 0, 0}, {2, 1, 1}));
        o = {{1, 2, 1}, 0, .05};
        res = pack_meshes(brick, o);
        require(res.bin_count == 1, "A rotated part must fit");
        bool rejected = 0;
        o.size = {.5, .5, .5};
        try {
            pack_meshes(brick, o);
        } catch(const runtime_error &) { rejected = 1; }
        require(rejected, "Oversized parts must fail without an invalid fallback");
        cout << "Geometry and packing regression checks passed\n";
    } catch(const exception &e) {
        cerr << e.what() << '\n';
        return 1;
    }
}
