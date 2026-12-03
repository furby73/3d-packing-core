#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "MeshIO.h"
#include "Packing.h"

using namespace std;
namespace fs = filesystem;

namespace {

void usage() {
    cout << "Usage: packer --width W --length L [--height H] [--gap G] [options] input.obj ...\n"
         << "  --width,  -w W    Container width (X)\n"
         << "  --height, -H H    Container height (Z) for the bin-count objective\n"
         << "  --length, -l L    Container length (Y)\n"
         << "  --gap,    -g G    Minimum surface clearance between models (default 0)\n"
         << "  -t seconds        Improvement time budget, excluding preparation and I/O (default 60)\n"
         << "  -o output.obj     Preview OBJ; also writes one local OBJ per bin for multiple bins\n"
         << "  -m transforms.txt One display placement matrix per input (12 values per row)\n"
         << "  --manifest path   JSON with bin membership and local matrices (default <output>.json)\n"
         << "  --objective NAME  bins (default) or height (one box, open Z)\n"
         << "  --rotations MODE  free (default) or orthogonal (24 right-angle orientations)\n"
         << "  --algorithm NAME  anneal (default) or constructive (randomized backtracking)\n"
         << "  --start-temperature T  Initial annealing temperature (default scales with the parts)\n"
         << "  --end-temperature T    Positive minimum annealing temperature (default scales with part count)\n"
         << "  --seed N          Random seed (default 42)\n"
         << "  -h, --help        Show help\n"
         << "  -v, --version     Show version\n"
         << "All dimensions and clearance use input coordinate units. Walls need no extra gap.\n"
         << "Both objectives return the best feasible layout found.\n";
}

double number(const string &s) {
    size_t used = 0;
    const double x = stod(s, &used);
    if(used != s.size() || !isfinite(x)) throw invalid_argument("Invalid number: " + s);
    return x;
}

string json_string(const string &s) {
    ostringstream out;
    out << '"';
    for(unsigned char c : s) {
        if(c == '"') out << "\\\"";
        else if(c == '\\') out << "\\\\";
        else if(c == '\n') out << "\\n";
        else if(c == '\r') out << "\\r";
        else if(c == '\t') out << "\\t";
        else if(c < 32) out << "\\u" << hex << setw(4) << setfill('0') << int(c) << dec;
        else out << c;
    }
    out << '"';
    return out.str();
}

// Row-major [R | t] taking an original OBJ vertex to bin-local (+ display offset) coordinates.
array<double, 12> matrix(const Mesh &mesh, const Placement &p, double offset = 0) {
    const Mat3 r = p.transform.matrix();
    Vec3 t = p.transform.pos - r.apply(mesh.centroid);
    t.x += offset;
    const double xyz[] = {t.x, t.y, t.z};
    array<double, 12> res{};
    for(int i = 0; i < 3; i++) {
        for(int j = 0; j < 3; j++) res[i * 4 + j] = r.m[i][j];
        res[i * 4 + 3] = xyz[i];
    }
    return res;
}

ofstream output(const string &path) {
    ofstream out;
    out.exceptions(ios::failbit | ios::badbit);
    out.open(path);
    out << setprecision(17);
    return out;
}

const size_t all_bins = numeric_limits<size_t>::max();

void write_obj(const string &path, const vector<Mesh> &meshes, const PackingResult &res, double stride,
               size_t only = all_bins) {
    auto out = output(path);
    size_t offset = 1;
    for(size_t i = 0; i < meshes.size(); i++) {
        const auto &p = res.placements[i];
        if(only != all_bins && p.bin != only) continue;
        out << "o bin_" << p.bin + 1 << "_mesh_" << i + 1 << '\n';
        const Mat3 r = p.transform.matrix();
        for(auto &v : meshes[i].vertices) {
            Vec3 q = r.apply(v) + p.transform.pos;
            if(only == all_bins) q.x += p.bin * stride;
            out << "v " << q.x << ' ' << q.y << ' ' << q.z << '\n';
        }
        const auto &f = meshes[i].indices;
        for(size_t j = 0; j < f.size(); j += 3)
            out << "f " << f[j] + offset << ' ' << f[j + 1] + offset << ' ' << f[j + 2] + offset << '\n';
        offset += meshes[i].vertices.size();
    }
    out.close();
}

} // namespace

int main(int argc, char **argv) {
    try {
        PackingOptions o{{0, 0, 0}};
        string obj_file, transforms_file, manifest_file;
        vector<string> inputs;
        bool positional = 0, has_height = 0;
        for(int i = 1; i < argc; i++) {
            const string arg = argv[i];
            auto value = [&]() {
                if(++i >= argc) throw invalid_argument(arg + " requires a value");
                return string(argv[i]);
            };
            if(positional) {
                inputs.push_back(arg);
                continue;
            }
            if(arg == "--") positional = 1;
            else if(arg == "-h" || arg == "--help") {
                usage();
                return 0;
            } else if(arg == "-v" || arg == "--version") {
                cout << "3D Packing Solver " << PACKER_VERSION << '\n';
                return 0;
            } else if(arg == "--width" || arg == "-w") o.size.x = number(value());
            else if(arg == "--height" || arg == "-H") o.size.z = number(value()), has_height = 1;
            else if(arg == "--length" || arg == "-l") o.size.y = number(value());
            else if(arg == "--gap" || arg == "-g") o.gap = number(value());
            else if(arg == "-t") o.seconds = number(value());
            else if(arg == "--start-temperature") o.start_temperature = number(value());
            else if(arg == "--end-temperature") o.end_temperature = number(value());
            else if(arg == "-o") obj_file = value();
            else if(arg == "-m") transforms_file = value();
            else if(arg == "--manifest") manifest_file = value();
            else if(arg == "--objective") {
                const auto s = value();
                if(s == "height") o.objective = Objective::height;
                else if(s == "bins") o.objective = Objective::bins;
                else throw invalid_argument("Unknown objective: " + s);
            } else if(arg == "--rotations") {
                const auto s = value();
                if(s == "orthogonal") o.orthogonal = true;
                else if(s == "free") o.orthogonal = false;
                else throw invalid_argument("Unknown rotation mode: " + s);
            } else if(arg == "--algorithm") {
                const auto s = value();
                if(s == "anneal") o.algorithm = Algorithm::anneal;
                else if(s == "constructive") o.algorithm = Algorithm::constructive;
                else throw invalid_argument("Unknown algorithm: " + s);
            } else if(arg == "--seed") {
                const string s = value();
                size_t used = 0;
                if(s.empty() || s[0] == '-') throw invalid_argument("Invalid seed");
                const auto seed = stoull(s, &used);
                if(used != s.size() || seed > numeric_limits<uint32_t>::max()) throw invalid_argument("Invalid seed");
                o.seed = uint32_t(seed);
            } else if(!arg.empty() && arg[0] == '-') throw invalid_argument("Unknown option: " + arg);
            else inputs.push_back(arg);
        }
        const bool height_mode = o.objective == Objective::height;
        if(height_mode && has_height) throw invalid_argument("Omit --height for the open-height objective");
        if(o.size.x <= 0 || o.size.y <= 0) throw invalid_argument("Specify positive --width and --length");
        if(!height_mode && o.size.z <= 0) throw invalid_argument("Specify positive --width, --height and --length");
        if(o.gap < 0 || o.seconds <= 0) throw invalid_argument("Gap must be nonnegative and time positive");
        if(inputs.empty()) throw invalid_argument("At least one input OBJ file is required");
        if(obj_file.empty() && transforms_file.empty()) obj_file = "output.obj";
        if(manifest_file.empty()) manifest_file = (transforms_file.empty() ? obj_file : transforms_file) + ".json";

        vector<Mesh> meshes;
        for(auto &input : inputs) {
            cout << "Loading " << input << "...\n";
            load_mesh(input, meshes);
        }
        const PackingResult res = pack_meshes(meshes, o, [height_mode](int percent, size_t bins, size_t target) {
            if(height_mode) cout << "Prog: " << percent << "%" << endl;
            else cout << "Prog: " << percent << "% | Trying: " << target << " | BestBins: " << bins << endl;
        });

        const double stride = bin_stride(o);
        vector<string> bin_files(res.bin_count);
        if(!obj_file.empty()) {
            if(res.bin_count == 1) bin_files[0] = obj_file;
            else
                for(size_t b = 0; b < res.bin_count; b++) {
                    ostringstream suffix;
                    suffix << "-bin-" << setw(3) << setfill('0') << b + 1 << ".obj";
                    const fs::path p = obj_file;
                    bin_files[b] = (p.parent_path() / (p.stem().string() + suffix.str())).string();
                }
        }
        vector<string> outputs = {manifest_file};
        if(!obj_file.empty()) outputs.push_back(obj_file);
        if(!transforms_file.empty()) outputs.push_back(transforms_file);
        if(res.bin_count > 1)
            for(auto &f : bin_files)
                if(!f.empty()) outputs.push_back(f);
        // never overwrite an input, or one output with another
        for(size_t i = 0; i < outputs.size(); i++) {
            const auto path = fs::weakly_canonical(outputs[i]);
            for(auto &input : inputs)
                if(path == fs::weakly_canonical(input))
                    throw invalid_argument("Output would overwrite input: " + outputs[i]);
            for(size_t j = 0; j < i; j++)
                if(path == fs::weakly_canonical(outputs[j])) throw invalid_argument("Output paths must be distinct");
        }

        if(!obj_file.empty()) {
            write_obj(obj_file, meshes, res, stride);
            if(res.bin_count > 1)
                for(size_t b = 0; b < res.bin_count; b++) write_obj(bin_files[b], meshes, res, 0, b);
        }
        if(!transforms_file.empty()) {
            auto out = output(transforms_file);
            for(size_t i = 0; i < meshes.size(); i++) {
                const auto m = matrix(meshes[i], res.placements[i], res.placements[i].bin * stride);
                for(size_t j = 0; j < m.size(); j++) out << m[j] << (j + 1 == m.size() ? '\n' : ' ');
            }
            out.close();
        }

        auto out = output(manifest_file);
        out << "{\n  \"schema_version\": 1,\n  \"width\": " << o.size.x
            << ", \"height\": " << (height_mode ? res.height : o.size.z) << ", \"length\": " << o.size.y
            << ", \"gap\": " << o.gap;
        if(height_mode) out << ",\n  \"objective\": \"height\", \"baseline_height\": " << res.baseline_height;
        out << ",\n  \"rotations\": " << json_string(o.orthogonal ? "orthogonal" : "free")
            << ",\n  \"bin_count\": " << res.bin_count
            << ",\n  \"algorithm\": " << json_string(o.algorithm == Algorithm::anneal ? "anneal" : "constructive")
            << ",\n  \"baseline_bin_count\": " << res.baseline_bin_count
            << ",\n  \"baseline_timed_out\": " << (res.baseline_timed_out ? "true" : "false")
            << ",\n  \"baseline_seconds\": " << res.baseline_seconds << ",\n  \"iterations\": " << res.iterations
            << ", \"restarts\": " << res.restarts << ",\n  \"search_seconds\": " << res.search_seconds
            << ", \"preparation_seconds\": " << res.preparation_seconds
            << ",\n  \"used_fallback\": " << (res.used_fallback ? "true" : "false")
            << ",\n  \"attempted_bin_counts\": [";
        for(size_t i = 0; i < res.attempted_bin_counts.size(); i++)
            out << res.attempted_bin_counts[i] << (i + 1 == res.attempted_bin_counts.size() ? "" : ", ");
        out << "],\n  \"bins\": [\n";
        for(size_t b = 0; b < res.bin_count; b++) {
            out << "    {\"id\": " << b << ", \"display_offset\": [" << b * stride << ", 0, 0], \"obj\": ";
            if(bin_files[b].empty()) out << "null";
            else out << json_string(fs::absolute(bin_files[b]).lexically_normal().string());
            out << '}' << (b + 1 == res.bin_count ? "\n" : ",\n");
        }
        out << "  ],\n  \"placements\": [\n";
        for(size_t i = 0; i < meshes.size(); i++) {
            out << "    {\"input_index\": " << i << ", \"input\": " << json_string(inputs[i])
                << ", \"bin\": " << res.placements[i].bin << ", \"matrix\": [";
            const auto m = matrix(meshes[i], res.placements[i]);
            for(size_t j = 0; j < m.size(); j++) out << m[j] << (j + 1 == m.size() ? "" : ", ");
            out << "]}" << (i + 1 == meshes.size() ? "\n" : ",\n");
        }
        out << "  ]\n}\n";
        out.close();

        if(height_mode) cout << "Best occupied height: " << setprecision(12) << res.height << '\n';
        else if(res.used_fallback) cout << "Search budget exhausted; returning the validated greedy fallback.\n";
        cout << "Done! Packed " << meshes.size() << " meshes into " << res.bin_count << " container(s), gap " << o.gap
             << ". Best feasible result found; global minimum is not guaranteed. Manifest: " << manifest_file << '\n';
        return 0;
    } catch(const exception &e) {
        cerr << "Error: " << e.what() << '\n';
        return 1;
    }
}
