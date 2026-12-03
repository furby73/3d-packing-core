#pragma once

#include <cstdint>
#include <functional>
#include <optional>
#include <vector>

#include "Collisions.h"

enum class Algorithm { anneal, constructive };
enum class Objective { bins, height };

struct PackingOptions {
    Vec3 size;           // container X = width, Y = length, Z = height; height objective: Z = 0 (open)
    double gap = 0;      // minimum surface distance between parts
    double seconds = 60; // search budget
    uint32_t seed = 42;
    Algorithm algorithm = Algorithm::anneal;
    Objective objective = Objective::bins;
    bool orthogonal = false;                                      // only the 24 right-angle rotations
    std::optional<double> start_temperature{}, end_temperature{}; // annealing; default scales with the parts
};

struct Placement {
    Transform transform; // centered mesh -> bin-local coordinates
    size_t bin = 0;
};

struct PackingResult {
    std::vector<Placement> placements; // input order
    size_t bin_count = 0;
    size_t iterations = 0;
    std::vector<size_t> attempted_bin_counts;
    bool used_fallback = false;
    size_t baseline_bin_count = 0;
    bool baseline_timed_out = false;
    double baseline_seconds = 0;
    size_t restarts = 0;
    double search_seconds = 0;
    double preparation_seconds = 0;
    double height = 0; // height objective: highest vertex above the floor
    double baseline_height = 0;
};

// percent, best known bin count, bin count being tried (0 while initializing)
using Progress = std::function<void(int, size_t, size_t)>;

PackingResult pack_meshes(const std::vector<Mesh> &meshes, const PackingOptions &o, const Progress &progress = {});
void validate_packing(const std::vector<Mesh> &meshes, const PackingOptions &o, const PackingResult &res);
double bin_stride(const PackingOptions &o);
