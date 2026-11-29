#include <chrono>
#include <fstream>
#include <iostream>
#include <limits>
#include <memory>
#include <mutex>
#include <string>

#include <nlohmann/json.hpp>

#include <meshcore/optimization/StripPackingProblem.h>
#include <meshcore/optimization/StripPackingSolution.h>
#include <meshcore/tasks/AbstractTaskObserver.h>

#include "DiscreteRotationStripPackingTask.h"
#include "FixedRotationStripPackingTask.h"

class TraceObserver final : public AbstractTaskObserver {
    std::chrono::steady_clock::time_point start = std::chrono::steady_clock::now();
    std::ofstream &trace;
    std::mutex mutex;

public:
    float best = std::numeric_limits<float>::max();
    long long bestMillis = -1;

    explicit TraceObserver(std::ofstream &trace) : trace(trace) { trace << "ms,height\n"; }

    void notify() override {}
    void notifyProgress(float) override {}
    void notifyStatus(const std::string &) override {}
    void notifyFinished() override {}
    void notifyStarted(const std::string &) override { start = std::chrono::steady_clock::now(); }

    void notifySolution(const std::shared_ptr<const AbstractSolution> &solution) override {
        const auto strip = std::dynamic_pointer_cast<const StripPackingSolution>(solution);
        if (!strip)
            return;
        const float height = strip->computeTotalHeight();
        const auto millis =
            std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count();
        std::lock_guard<std::mutex> lock(mutex);
        if (height < best) {
            best = height;
            bestMillis = millis;
            trace << millis << ',' << height << '\n';
            trace.flush();
        }
    }
};

template <typename Task>
int runTask(Task &task, TraceObserver &observer, const std::string &outPath, nlohmann::ordered_json meta) {
    const auto start = std::chrono::steady_clock::now();
    task.registerObserver(&observer);
    task.start();
    task.join();
    const auto elapsed =
        std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count();
    const auto result = task.getResult();
    auto json = result->toJson();
    meta["elapsed_ms"] = elapsed;
    meta["feasible"] = result->isFeasible();
    meta["best_trace_height"] = observer.best;
    meta["best_trace_ms"] = observer.bestMillis;
    json["run"] = meta;
    std::ofstream out(outPath);
    out << json.dump(2);
    std::cerr << "result height " << result->computeTotalHeight() << " feasible " << result->isFeasible() << " in "
              << elapsed << " ms" << std::endl;
    return result->isFeasible() ? 0 : 2;
}

int main(int argc, char **argv) {
    if (argc != 9) {
        std::cerr << "usage: sparrow_cli <instance> <rotations|0> <seed> <explore_s> <compress_s> <workers> <out.json> "
                     "<trace.csv>"
                  << std::endl;
        return 1;
    }
    const std::string instance = argv[1];
    const int rotations = std::stoi(argv[2]);
    SparrowOptions options;
    options.seed = std::stoi(argv[3]);
    options.exploreTimeMillis = static_cast<long long>(std::stod(argv[4]) * 1000.0);
    options.compressionTimeMillis = static_cast<long long>(std::stod(argv[5]) * 1000.0);
    options.nWorkers = std::stoi(argv[6]);
    std::ofstream trace(argv[8]);
    TraceObserver observer(trace);

    nlohmann::ordered_json meta;
    meta["instance"] = instance;
    meta["rotations"] = rotations;
    meta["seed"] = options.seed;
    meta["explore_ms"] = options.exploreTimeMillis;
    meta["compression_ms"] = options.compressionTimeMillis;
    meta["workers"] = options.nWorkers;

    const auto problem = StripPackingProblem::fromInstancePath(instance, ObjectOrigin::AlignToMinimum);
    if (rotations == 0) {
        FixedRotationStripPackingTask task(problem, options);
        return runTask(task, observer, argv[7], meta);
    }
    DiscreteRotationStripPackingTask task(problem, rotations, options);
    return runTask(task, observer, argv[7], meta);
}
