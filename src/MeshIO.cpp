#include "MeshIO.h"

#include <cmath>
#include <iostream>
#include <stdexcept>
#include <tiny_obj_loader.h>

using namespace std;

void load_mesh(const string &file, vector<Mesh> &meshes) {
    tinyobj::ObjReader reader;
    if(!reader.ParseFromFile(file, tinyobj::ObjReaderConfig{}))
        throw runtime_error("Failed to parse " + file + ": " + reader.Error());
    const auto &xyz = reader.GetAttrib().vertices;
    vector<int> id(xyz.size() / 3, -1); // unused OBJ vertices are dropped
    Mesh mesh;
    for(auto &shape : reader.GetShapes()) {
        for(auto cnt : shape.mesh.num_face_vertices)
            if(cnt != 3) throw runtime_error("Could not triangulate " + file);
        for(auto &index : shape.mesh.indices) {
            const int v = index.vertex_index;
            if(v < 0 || size_t(v) >= id.size()) throw runtime_error("Invalid vertex index in " + file);
            if(id[v] < 0) {
                Vec3 p = {xyz[3 * v], xyz[3 * v + 1], xyz[3 * v + 2]};
                if(!isfinite(p.x) || !isfinite(p.y) || !isfinite(p.z))
                    throw runtime_error("Non-finite coordinates in " + file);
                id[v] = mesh.vertices.size();
                mesh.vertices.push_back(p);
            }
            mesh.indices.push_back(id[v]);
        }
    }
    if(mesh.indices.empty()) throw runtime_error("No triangle faces in " + file);
    Vec3 sum = {0, 0, 0};
    for(auto &v : mesh.vertices) sum = sum + v;
    mesh.centroid = sum * (1.0 / mesh.vertices.size());
    for(auto &v : mesh.vertices) v = v - mesh.centroid;
    for(size_t i = 0; i < mesh.indices.size(); i += 3) {
        const Vec3 a = mesh.vertices[mesh.indices[i + 1]] - mesh.vertices[mesh.indices[i]];
        const Vec3 b = mesh.vertices[mesh.indices[i + 2]] - mesh.vertices[mesh.indices[i]];
        if(a.length_sq() == 0 || b.length_sq() == 0 || cross(a, b).length_sq() <= 1e-28 * a.length_sq() * b.length_sq())
            throw runtime_error("Degenerate triangle in " + file);
    }
    cout << "  Building BVH for " << mesh.indices.size() / 3 << " triangles...\n";
    build_bvh(mesh);
    meshes.push_back(move(mesh));
}
