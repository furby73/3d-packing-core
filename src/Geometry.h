#pragma once

#include <algorithm>
#include <cmath>
#include <limits>

template <typename T, typename U> inline bool umin(T &a, const U &b) {
    if(a > b) {
        a = b;
        return 1;
    }
    return 0;
}
template <typename T, typename U> inline bool umax(T &a, const U &b) {
    if(a < b) {
        a = b;
        return 1;
    }
    return 0;
}

struct Vec3 {
    double x, y, z;

    Vec3 operator+(const Vec3 &o) const { return {x + o.x, y + o.y, z + o.z}; }
    Vec3 operator-(const Vec3 &o) const { return {x - o.x, y - o.y, z - o.z}; }
    Vec3 operator*(double s) const { return {x * s, y * s, z * s}; }

    double length_sq() const { return x * x + y * y + z * z; }
    double length() const { return std::sqrt(length_sq()); }
};

inline double dot(const Vec3 &a, const Vec3 &b) { return a.x * b.x + a.y * b.y + a.z * b.z; }

inline Vec3 cross(const Vec3 &a, const Vec3 &b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}

struct Mat3 {
    double m[3][3];

    Vec3 apply(const Vec3 &v) const {
        return {m[0][0] * v.x + m[0][1] * v.y + m[0][2] * v.z, m[1][0] * v.x + m[1][1] * v.y + m[1][2] * v.z,
                m[2][0] * v.x + m[2][1] * v.y + m[2][2] * v.z};
    }

    // R^T * v, the inverse rotation.
    Vec3 apply_transposed(const Vec3 &v) const {
        return {m[0][0] * v.x + m[1][0] * v.y + m[2][0] * v.z, m[0][1] * v.x + m[1][1] * v.y + m[2][1] * v.z,
                m[0][2] * v.x + m[1][2] * v.y + m[2][2] * v.z};
    }

    // R^T * o
    Mat3 transposed_times(const Mat3 &o) const {
        Mat3 res{};
        for(int i = 0; i < 3; i++)
            for(int j = 0; j < 3; j++) res.m[i][j] = m[0][i] * o.m[0][j] + m[1][i] * o.m[1][j] + m[2][i] * o.m[2][j];
        return res;
    }
};

struct Transform {
    Vec3 pos = {0, 0, 0};
    Vec3 rot = {0, 0, 0}; // degrees

    Mat3 matrix() const {
        constexpr double deg = 3.14159265358979323846 / 180.0;
        const double cx = std::cos(rot.x * deg), sx = std::sin(rot.x * deg);
        const double cy = std::cos(rot.y * deg), sy = std::sin(rot.y * deg);
        const double cz = std::cos(rot.z * deg), sz = std::sin(rot.z * deg);
        return Mat3{{{cy * cz, -cy * sz, sy},
                     {cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy},
                     {sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy}}};
    }
};

struct AABB {
    static constexpr double inf = std::numeric_limits<double>::infinity();
    Vec3 min = {inf, inf, inf};
    Vec3 max = {-inf, -inf, -inf};

    void expand(const Vec3 &p) {
        umin(min.x, p.x);
        umin(min.y, p.y);
        umin(min.z, p.z);
        umax(max.x, p.x);
        umax(max.y, p.y);
        umax(max.z, p.z);
    }

    double volume() const {
        if(max.x < min.x || max.y < min.y || max.z < min.z) return 0;
        return (max.x - min.x) * (max.y - min.y) * (max.z - min.z);
    }

    bool contains(const Vec3 &p) const {
        return p.x >= min.x && p.x <= max.x && p.y >= min.y && p.y <= max.y && p.z >= min.z && p.z <= max.z;
    }
};
