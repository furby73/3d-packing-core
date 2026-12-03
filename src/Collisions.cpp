#include "Collisions.h"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numeric>
#include <stdexcept>

using namespace std;

namespace {

double box_dist_sq(const AABB &a, const AABB &b) {
    const double x = max({0.0, a.min.x - b.max.x, b.min.x - a.max.x});
    const double y = max({0.0, a.min.y - b.max.y, b.min.y - a.max.y});
    const double z = max({0.0, a.min.z - b.max.z, b.min.z - a.max.z});
    return x * x + y * y + z * z;
}

bool overlap_on_axis(const Vec3 &axis, const Vec3 p[3], const Vec3 q[3], double eps_sq) {
    if(axis.length_sq() <= eps_sq) return true;
    double lo_a = dot(axis, p[0]), hi_a = lo_a;
    double lo_b = dot(axis, q[0]), hi_b = lo_b;
    for(int i = 1; i < 3; i++) {
        const double a = dot(axis, p[i]), b = dot(axis, q[i]);
        umin(lo_a, a);
        umax(hi_a, a);
        umin(lo_b, b);
        umax(hi_b, b);
    }
    return !(hi_a < lo_b || hi_b < lo_a);
}

bool triangles_intersect(const Vec3 p[3], const Vec3 q[3]) {
    const Vec3 ea[3] = {p[1] - p[0], p[2] - p[1], p[0] - p[2]};
    const Vec3 eb[3] = {q[1] - q[0], q[2] - q[1], q[0] - q[2]};
    const Vec3 na = cross(ea[0], ea[1]), nb = cross(eb[0], eb[1]);
    if(!overlap_on_axis(na, p, q, 0) || !overlap_on_axis(nb, p, q, 0)) return false;
    for(auto &a : ea)
        for(auto &b : eb)
            if(!overlap_on_axis(cross(a, b), p, q, 1e-24 * a.length_sq() * b.length_sq())) return false;
    // Coplanar triangles: all axes above are normal to the plane, so test in-plane ones too.
    if(cross(na, nb).length_sq() <= 1e-24 * na.length_sq() * nb.length_sq()) {
        for(auto &e : ea)
            if(!overlap_on_axis(cross(na, e), p, q, 0)) return false;
        for(auto &e : eb)
            if(!overlap_on_axis(cross(nb, e), p, q, 0)) return false;
    }
    return true;
}

double point_segment_sq(const Vec3 &p, const Vec3 &a, const Vec3 &b) {
    const Vec3 e = b - a;
    const double t = e.length_sq() > 0 ? clamp(dot(p - a, e) / e.length_sq(), 0.0, 1.0) : 0;
    return (p - (a + e * t)).length_sq();
}

double point_triangle_sq(const Vec3 &p, const Vec3 t[3]) {
    const Vec3 a = t[0], b = t[1], c = t[2], ab = b - a, ac = c - a, ap = p - a;
    if(cross(ab, ac).length_sq() <= 1e-28 * ab.length_sq() * ac.length_sq())
        return min({point_segment_sq(p, a, b), point_segment_sq(p, b, c), point_segment_sq(p, c, a)});
    const double d1 = dot(ab, ap), d2 = dot(ac, ap);
    if(d1 <= 0 && d2 <= 0) return ap.length_sq();
    const Vec3 bp = p - b;
    const double d3 = dot(ab, bp), d4 = dot(ac, bp);
    if(d3 >= 0 && d4 <= d3) return bp.length_sq();
    const double vc = d1 * d4 - d3 * d2;
    if(vc <= 0 && d1 >= 0 && d3 <= 0) return (p - (a + ab * (d1 / (d1 - d3)))).length_sq();
    const Vec3 cp = p - c;
    const double d5 = dot(ab, cp), d6 = dot(ac, cp);
    if(d6 >= 0 && d5 <= d6) return cp.length_sq();
    const double vb = d5 * d2 - d1 * d6;
    if(vb <= 0 && d2 >= 0 && d6 <= 0) return (p - (a + ac * (d2 / (d2 - d6)))).length_sq();
    const double va = d3 * d6 - d5 * d4;
    if(va <= 0 && d4 >= d3 && d5 >= d6) return (p - (b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6))))).length_sq();
    const double den = 1 / (va + vb + vc);
    return (p - (a + ab * (vb * den) + ac * (vc * den))).length_sq();
}

double segment_dist_sq(const Vec3 &p, const Vec3 &q, const Vec3 &r, const Vec3 &s) {
    const Vec3 a = q - p, b = s - r, d = p - r;
    const double aa = dot(a, a), bb = dot(b, b), ab = dot(a, b), ad = dot(a, d), bd = dot(b, d);
    if(aa == 0) return point_segment_sq(p, r, s);
    if(bb == 0) return point_segment_sq(r, p, q);
    const double den = aa * bb - ab * ab;
    double u = den > 1e-15 * aa * bb ? clamp((ab * bd - ad * bb) / den, 0.0, 1.0) : 0;
    double v = (ab * u + bd) / bb;
    if(v < 0) {
        v = 0;
        u = clamp(-ad / aa, 0.0, 1.0);
    } else if(v > 1) {
        v = 1;
        u = clamp((ab - ad) / aa, 0.0, 1.0);
    }
    return (d + a * u - b * v).length_sq();
}

bool triangles_too_close(const Vec3 p[3], const Vec3 q[3], double gap_sq) {
    if(triangles_intersect(p, q)) return true;
    if(gap_sq <= 0) return false;
    for(int i = 0; i < 3; i++) {
        if(point_triangle_sq(p[i], q) < gap_sq || point_triangle_sq(q[i], p) < gap_sq) return true;
        for(int j = 0; j < 3; j++)
            if(segment_dist_sq(p[i], p[(i + 1) % 3], q[j], q[(j + 1) % 3]) < gap_sq) return true;
    }
    return false;
}

bool surface_conflict(const BVHNode &a, const Mesh &ma, const BVHNode &b, const Mesh &mb, const Mat3 &r, const Vec3 &t,
                      double gap_sq) {
    const AABB bb = transform_aabb(b.box, r, t);
    if(box_dist_sq(a.box, bb) > gap_sq) return false;
    if(a.leaf() && b.leaf()) {
        for(int ia : a.tris)
            for(int ib : b.tris) {
                Vec3 p[3], q[3];
                for(int i = 0; i < 3; i++) {
                    p[i] = ma.vertices[ma.indices[ia * 3 + i]];
                    q[i] = r.apply(mb.vertices[mb.indices[ib * 3 + i]]) + t;
                }
                if(triangles_too_close(p, q, gap_sq)) return true;
            }
        return false;
    }
    if(b.leaf() || (!a.leaf() && a.box.volume() > bb.volume()))
        return surface_conflict(*a.left, ma, b, mb, r, t, gap_sq) ||
               surface_conflict(*a.right, ma, b, mb, r, t, gap_sq);
    return surface_conflict(a, ma, *b.left, mb, r, t, gap_sq) || surface_conflict(a, ma, *b.right, mb, r, t, gap_sq);
}

bool ray_box(const Vec3 &o, const Vec3 &d, const AABB &b) {
    double near = 0, far = 1e300;
    const double oo[] = {o.x, o.y, o.z}, dd[] = {d.x, d.y, d.z};
    const double lo[] = {b.min.x, b.min.y, b.min.z}, hi[] = {b.max.x, b.max.y, b.max.z};
    for(int i = 0; i < 3; i++) {
        if(abs(dd[i]) < 1e-15) {
            if(oo[i] < lo[i] || oo[i] > hi[i]) return false;
            continue;
        }
        double x = (lo[i] - oo[i]) / dd[i], y = (hi[i] - oo[i]) / dd[i];
        if(x > y) swap(x, y);
        umax(near, x);
        umin(far, y);
        if(near > far) return false;
    }
    return true;
}

void ray_hits(const BVHNode &node, const Mesh &mesh, const Vec3 &o, const Vec3 &d, vector<double> &hits) {
    if(!ray_box(o, d, node.box)) return;
    if(!node.leaf()) {
        ray_hits(*node.left, mesh, o, d, hits);
        ray_hits(*node.right, mesh, o, d, hits);
        return;
    }
    for(int i : node.tris) {
        const Vec3 a = mesh.vertices[mesh.indices[i * 3]], b = mesh.vertices[mesh.indices[i * 3 + 1]],
                   c = mesh.vertices[mesh.indices[i * 3 + 2]];
        const Vec3 e = b - a, f = c - a, h = cross(d, f), s = o - a;
        const double det = dot(e, h);
        if(abs(det) < 1e-14 * e.length() * f.length()) continue;
        const double u = dot(s, h) / det;
        const Vec3 q = cross(s, e);
        const double v = dot(d, q) / det, t = dot(f, q) / det;
        if(u >= -1e-12 && v >= -1e-12 && u + v <= 1 + 1e-12 && t > 0) hits.push_back(t);
    }
}

// Majority vote over three rays; hits on a shared edge count once.
bool inside(const Mesh &mesh, const Vec3 &p, double eps) {
    if(!mesh.bvh->box.contains(p)) return false;
    const Vec3 dirs[] = {
        {0.7385489, 0.4431293, 0.5076391}, {-0.5144958, 0.6859943, -0.5144958}, {0.312317, -0.821143, 0.477719}};
    int votes = 0;
    for(auto &d : dirs) {
        vector<double> hits;
        ray_hits(*mesh.bvh, mesh, p, d, hits);
        sort(hits.begin(), hits.end());
        int cnt = 0;
        double last = -1e300;
        for(double t : hits)
            if(t - last > eps) cnt++, last = t;
        votes += cnt % 2;
    }
    return votes >= 2;
}

bool on_surface(const BVHNode &node, const Mesh &mesh, const Vec3 &p, double tol_sq) {
    if(box_dist_sq({p, p}, node.box) > tol_sq) return false;
    if(!node.leaf()) return on_surface(*node.left, mesh, p, tol_sq) || on_surface(*node.right, mesh, p, tol_sq);
    for(int f : node.tris) {
        const Vec3 tri[] = {mesh.vertices[mesh.indices[3 * f]], mesh.vertices[mesh.indices[3 * f + 1]],
                            mesh.vertices[mesh.indices[3 * f + 2]]};
        if(point_triangle_sq(p, tri) <= tol_sq) return true;
    }
    return false;
}

unique_ptr<BVHNode> build(const Mesh &mesh, const vector<Vec3> &centers, vector<int> &tris, size_t l, size_t r) {
    auto node = make_unique<BVHNode>();
    for(size_t i = l; i < r; i++)
        for(int k = 0; k < 3; k++) node->box.expand(mesh.vertices[mesh.indices[tris[i] * 3 + k]]);
    if(r - l <= 4) {
        node->tris.assign(tris.begin() + l, tris.begin() + r);
        return node;
    }
    const Vec3 ext = node->box.max - node->box.min;
    const int axis = ext.y >= ext.x && ext.y >= ext.z ? 1 : (ext.z >= ext.x ? 2 : 0);
    const size_t m = (l + r) / 2;
    auto coord = [axis](const Vec3 &v) { return axis == 0 ? v.x : axis == 1 ? v.y : v.z; };
    nth_element(tris.begin() + l, tris.begin() + m, tris.begin() + r,
                [&](int a, int b) { return coord(centers[a]) < coord(centers[b]); });
    node->left = build(mesh, centers, tris, l, m);
    node->right = build(mesh, centers, tris, m, r);
    return node;
}

} // namespace

void build_bvh(Mesh &mesh) {
    if(mesh.indices.empty() || mesh.indices.size() % 3) throw runtime_error("Mesh must contain triangles");
    vector<int> par(mesh.vertices.size());
    iota(par.begin(), par.end(), 0);
    auto root = [&](int v) {
        while(par[v] != v) v = par[v] = par[par[v]];
        return v;
    };
    vector<Vec3> centers(mesh.indices.size() / 3);
    vector<int> tris(centers.size());
    iota(tris.begin(), tris.end(), 0);
    for(size_t i = 0; i < centers.size(); i++) {
        const int a = mesh.indices[3 * i], b = mesh.indices[3 * i + 1], c = mesh.indices[3 * i + 2];
        par[root(b)] = root(a);
        par[root(c)] = root(a);
        centers[i] = (mesh.vertices[a] + mesh.vertices[b] + mesh.vertices[c]) * (1.0 / 3);
    }
    mesh.component_vertices.clear();
    vector<bool> seen(par.size());
    for(int v : mesh.indices)
        if(!seen[root(v)]) {
            seen[root(v)] = 1;
            mesh.component_vertices.push_back(v);
        }
    mesh.bvh = build(mesh, centers, tris, 0, tris.size());
}

AABB transform_aabb(const AABB &local, const Mat3 &r, const Vec3 &pos) {
    const double lo[] = {local.min.x, local.min.y, local.min.z}, hi[] = {local.max.x, local.max.y, local.max.z};
    double a[] = {pos.x, pos.y, pos.z}, b[] = {pos.x, pos.y, pos.z};
    for(int i = 0; i < 3; i++)
        for(int j = 0; j < 3; j++) {
            const double x = r.m[i][j] * lo[j], y = r.m[i][j] * hi[j];
            a[i] += min(x, y);
            b[i] += max(x, y);
        }
    return {{a[0], a[1], a[2]}, {b[0], b[1], b[2]}};
}

AABB tight_aabb(const Mesh &mesh, const Mat3 &r, const Vec3 &pos) {
    AABB box;
    for(auto &v : mesh.vertices) box.expand(r.apply(v) + pos);
    return box;
}

bool meshes_conflict(const Mesh &a, const Mat3 &ra, const Vec3 &pa, const AABB &ba, const Mesh &b, const Mat3 &rb,
                     const Vec3 &pb, const AABB &bb, double gap) {
    const double scale = max({(ba.max - ba.min).length(), (bb.max - bb.min).length(), gap, 1e-12});
    const double eps = 1e-9 * scale;
    // At zero gap, boxes touching on one axis cannot have overlapping interiors.
    if(gap == 0 && ba.volume() > 0 && bb.volume() > 0 &&
       (min(ba.max.x, bb.max.x) - max(ba.min.x, bb.min.x) <= eps ||
        min(ba.max.y, bb.max.y) - max(ba.min.y, bb.min.y) <= eps ||
        min(ba.max.z, bb.max.z) - max(ba.min.z, bb.min.z) <= eps))
        return false;
    const double g = max(0.0, gap - eps);
    if(box_dist_sq(ba, bb) > gap * gap) return false;
    const Mat3 rel = ra.transposed_times(rb);
    const Vec3 shift = ra.apply_transposed(pb - pa);
    if(surface_conflict(*a.bvh, a, *b.bvh, b, rel, shift, g * g)) return true;
    // A contained component's sample can lie on the enclosing surface up to roundoff,
    // where ray parity is undefined.
    const double roundoff = 64 * numeric_limits<double>::epsilon() * scale;
    auto contained = [&](const Mesh &mesh, const Vec3 &p) {
        return inside(mesh, p, eps) || on_surface(*mesh.bvh, mesh, p, roundoff * roundoff);
    };
    for(int v : a.component_vertices)
        if(contained(b, rb.apply_transposed(ra.apply(a.vertices[v]) + pa - pb))) return true;
    for(int v : b.component_vertices)
        if(contained(a, ra.apply_transposed(rb.apply(b.vertices[v]) + pb - pa))) return true;
    return false;
}
