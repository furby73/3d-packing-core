#pragma once

#include <memory>
#include <vector>

#include "Geometry.h"

struct BVHNode {
    AABB box;
    std::unique_ptr<BVHNode> left, right;
    std::vector<int> tris;
    bool leaf() const { return !left && !right; }
};

struct Mesh {
    std::vector<Vec3> vertices;
    std::vector<int> indices;
    std::unique_ptr<BVHNode> bvh;
    Vec3 centroid = {0, 0, 0};
    std::vector<int> component_vertices; // one vertex per connected component, for containment checks
};

void build_bvh(Mesh &mesh);
AABB transform_aabb(const AABB &local, const Mat3 &r, const Vec3 &pos);
AABB tight_aabb(const Mesh &mesh, const Mat3 &r, const Vec3 &pos);

// Exact triangle distance on the original geometry. The gap is a surface distance;
// closed components are also tested for containment. At zero gap boxes may touch.
bool meshes_conflict(const Mesh &a, const Mat3 &ra, const Vec3 &pa, const AABB &ba, const Mesh &b, const Mat3 &rb,
                     const Vec3 &pb, const AABB &bb, double gap);
